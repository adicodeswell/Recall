"""Session creation, grading, hints, retry, and summary endpoints."""

import json
import time

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncEngine
from sqlmodel.ext.asyncio.session import AsyncSession

from app.api.v1.documents import get_index_store
from app.core.auth import check_and_consume_demo_quota, get_current_user
from app.core.config import Settings, get_app_settings
from app.core.exceptions import RecallError
from app.core.security import llm_headers_dependency, resolve_llm_config
from app.db.database import get_db_engine
from app.db.models import AttemptRecord, ConceptSchedule, SessionRecord, User
from app.schemas.assessment import (
    AnswerSubmitRequest,
    FeedbackResponse,
    GeneratedQuestion,
    HintResponse,
)
from app.schemas.session import SessionConfigRequest, SessionResponse, SessionSummaryResponse
from app.services.ai.generator import generate_retry_questions, generate_verified_questions
from app.services.ai.grader import build_hint, evaluate_submission
from app.services.ai.llm_factory import create_chat_model
from app.services.retrieval.selector import select_evidence
from app.services.retrieval.vector_store import DocumentIndexStore
from app.services.revision.aggregator import build_session_summary
from app.services.revision.scheduler import compute_next_schedule
from app.services.session_store import (
    SessionStore,
    StoredAttempt,
    StoredSession,
    to_public_session,
)

router = APIRouter(prefix="/sessions", tags=["sessions"])


def get_session_store(request: Request) -> SessionStore:
    """Return the app-scoped SessionStore, creating it lazily on first use."""
    store = getattr(request.app.state, "session_store", None)
    if store is None:
        store = SessionStore()
        request.app.state.session_store = store
    return store


async def _save_session_to_db(engine: AsyncEngine, stored: StoredSession) -> None:
    """Persist or update a StoredSession in SQLite so it survives restarts."""
    questions_payload = [q.model_dump() for q in stored.questions]
    attempts_payload = {k: v.model_dump() for k, v in stored.attempts.items()}

    async with AsyncSession(engine, expire_on_commit=False) as db:
        row = await db.get(SessionRecord, stored.session_id)
        if row is None:
            row = SessionRecord(
                id=stored.session_id,
                user_id=stored.user_id,
                status=stored.status,
                config_json=stored.config.model_dump_json(),
                questions_json=json.dumps(questions_payload),
                hints_used_json=json.dumps(sorted(stored.hints_used)),
                attempts_json=json.dumps(attempts_payload),
                insufficient_evidence_note=stored.insufficient_evidence_note,
                processing_ms=stored.processing_ms,
                is_retry_session=stored.is_retry_session,
            )
        else:
            row.status = stored.status
            row.hints_used_json = json.dumps(sorted(stored.hints_used))
            row.attempts_json = json.dumps(attempts_payload)
        db.add(row)
        await db.commit()


async def _get_user_session(
    session_id: str,
    user_id: str,
    session_store: SessionStore,
    engine: AsyncEngine,
) -> StoredSession:
    """Fetch a user's session from memory or hydrate it from SQLite."""
    stored = session_store.get(session_id, user_id=user_id)
    if stored is not None:
        return stored

    async with AsyncSession(engine, expire_on_commit=False) as db:
        row = await db.get(SessionRecord, session_id)

    if row is None or row.user_id != user_id:
        raise RecallError(
            code="SESSION_NOT_FOUND",
            message=f"Session '{session_id}' was not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    questions = [GeneratedQuestion.model_validate(q) for q in json.loads(row.questions_json)]
    raw_attempts = json.loads(row.attempts_json)
    attempts = {k: StoredAttempt.model_validate(v) for k, v in raw_attempts.items()}
    hydrated = StoredSession(
        session_id=row.id,
        user_id=row.user_id,
        status=row.status,  # type: ignore[arg-type]
        config=SessionConfigRequest.model_validate_json(row.config_json),
        insufficient_evidence_note=row.insufficient_evidence_note,
        processing_ms=row.processing_ms,
        is_retry_session=row.is_retry_session,
        questions=questions,
        hints_used=set(json.loads(row.hints_used_json)),
        attempts=attempts,
    )
    session_store._sessions[hydrated.session_id] = hydrated
    return hydrated


async def _record_attempt_in_db(
    engine: AsyncEngine,
    user_id: str,
    session_id: str,
    document_id: str,
    topic: str,
    question_id: str,
    chunk_ids: list[str],
    feedback: FeedbackResponse,
    is_retry: bool,
    confidence_level: int | None,
) -> None:
    """Persist an attempt and update the user's concept spaced-repetition schedule."""
    concept_id = f"{user_id}::{document_id}::{topic.strip().lower()}"

    async with AsyncSession(engine, expire_on_commit=False) as db:
        db.add(
            AttemptRecord(
                user_id=user_id,
                session_id=session_id,
                question_id=question_id,
                document_id=document_id,
                topic=topic,
                verdict=feedback.verdict,
                is_retry=is_retry,
                hint_used=feedback.hint_used,
                confidence_level=confidence_level,
            )
        )

        schedule = await db.get(ConceptSchedule, concept_id)
        if schedule is None:
            schedule = ConceptSchedule(
                id=concept_id,
                user_id=user_id,
                document_id=document_id,
                topic=topic,
                chunk_ids_json=json.dumps(chunk_ids),
            )

        compute_next_schedule(
            schedule=schedule,
            verdict=feedback.verdict,
            hint_used=feedback.hint_used,
            points=feedback.points,
            confidence_level=confidence_level,
            is_retry=is_retry,
        )
        db.add(schedule)
        await db.commit()


@router.post(
    "",
    response_model=SessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new diagnostic revision session",
)
async def create_session(
    payload: SessionConfigRequest,
    request: Request,
    user: User = Depends(get_current_user),
    llm_headers: tuple[str | None, str | None, str | None] = Depends(llm_headers_dependency),
    settings: Settings = Depends(get_app_settings),
    index_store: DocumentIndexStore = Depends(get_index_store),
    session_store: SessionStore = Depends(get_session_store),
    engine: AsyncEngine = Depends(get_db_engine),
) -> SessionResponse:
    """Select evidence, generate verified questions, and return public session state."""
    started = time.perf_counter()
    provider_hdr, key_hdr, model_hdr = llm_headers
    llm_config = resolve_llm_config(settings, provider_hdr, key_hdr, model_hdr)

    top_k = min(15, max(5, payload.question_count + 2))
    chunks = select_evidence(
        store=index_store,
        document_ids=payload.document_ids,
        topic=payload.topic,
        top_k=top_k,
        user_id=user.id,
    )

    await check_and_consume_demo_quota(user, llm_config.is_byok, engine, settings)

    chat_model = getattr(request.app.state, "chat_model_override", None)
    if chat_model is None:
        chat_model = create_chat_model(config=llm_config, settings=settings)

    questions, note = generate_verified_questions(
        chunks=chunks,
        config=payload,
        chat_model=chat_model,
    )
    elapsed_ms = int((time.perf_counter() - started) * 1000)

    stored = session_store.create(
        config=payload,
        questions=questions,
        insufficient_evidence_note=note,
        processing_ms=elapsed_ms,
        user_id=user.id,
    )
    await _save_session_to_db(engine, stored)
    return to_public_session(stored)


@router.get(
    "/{session_id}",
    response_model=SessionResponse,
    summary="Get public session state without exposing hidden rubrics",
)
async def get_session(
    session_id: str,
    user: User = Depends(get_current_user),
    session_store: SessionStore = Depends(get_session_store),
    engine: AsyncEngine = Depends(get_db_engine),
) -> SessionResponse:
    """Fetch a user's session by ID with all grading rubrics and evidence stripped."""
    stored = await _get_user_session(session_id, user.id, session_store, engine)
    return to_public_session(stored)


@router.post(
    "/{session_id}/questions/{question_id}/hint",
    response_model=HintResponse,
    summary="Request an opt-in non-spoiling hint for a question",
)
async def request_hint(
    session_id: str,
    question_id: str,
    user: User = Depends(get_current_user),
    session_store: SessionStore = Depends(get_session_store),
    engine: AsyncEngine = Depends(get_db_engine),
) -> HintResponse:
    """Return a bounded hint and mark hint_used=True for this question."""
    stored = await _get_user_session(session_id, user.id, session_store, engine)
    question = next((q for q in stored.questions if q.question_id == question_id), None)
    if question is None:
        raise RecallError(
            code="QUESTION_NOT_FOUND",
            message=f"Question '{question_id}' was not found in this session.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if not stored.config.allow_hints:
        raise RecallError(
            code="HINTS_DISABLED",
            message="Hints are disabled for this session.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    stored.hints_used.add(question_id)
    await _save_session_to_db(engine, stored)
    return HintResponse(question_id=question_id, hint=build_hint(question))


@router.post(
    "/{session_id}/questions/{question_id}/submit",
    response_model=FeedbackResponse,
    summary="Submit an answer, MCQ choice, or skip for evaluation",
)
async def submit_answer(
    session_id: str,
    question_id: str,
    payload: AnswerSubmitRequest,
    request: Request,
    user: User = Depends(get_current_user),
    llm_headers: tuple[str | None, str | None, str | None] = Depends(llm_headers_dependency),
    settings: Settings = Depends(get_app_settings),
    index_store: DocumentIndexStore = Depends(get_index_store),
    session_store: SessionStore = Depends(get_session_store),
    engine: AsyncEngine = Depends(get_db_engine),
) -> FeedbackResponse:
    """Grade an attempt, persist revision schedule updates, and return feedback."""
    stored = await _get_user_session(session_id, user.id, session_store, engine)
    question = next((q for q in stored.questions if q.question_id == question_id), None)
    if question is None:
        raise RecallError(
            code="QUESTION_NOT_FOUND",
            message=f"Question '{question_id}' was not found in this session.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    chat_model = getattr(request.app.state, "chat_model_override", None)
    needs_llm = question.question_type == "free_text" and not payload.is_skipped and bool((payload.answer_text or "").strip())
    if needs_llm:
        provider_hdr, key_hdr, model_hdr = llm_headers
        llm_config = resolve_llm_config(settings, provider_hdr, key_hdr, model_hdr)
        await check_and_consume_demo_quota(user, llm_config.is_byok, engine, settings)
        if chat_model is None:
            chat_model = create_chat_model(config=llm_config, settings=settings)

    hint_used = question_id in stored.hints_used
    feedback = evaluate_submission(
        question=question,
        payload=payload,
        strictness=stored.config.strictness,
        hint_used=hint_used,
        chat_model=chat_model,
        index_store=index_store,
        document_ids=stored.config.document_ids,
    )

    stored.attempts[question_id] = StoredAttempt(
        question_id=question_id,
        topic=question.topic,
        verdict=feedback.verdict,
        points=feedback.points,
        hint_used=hint_used,
        is_retry=stored.is_retry_session,
        confidence_level=payload.confidence_level,
    )
    await _save_session_to_db(engine, stored)

    chunk_ids = [ev.chunk_id for ev in question.evidence]
    await _record_attempt_in_db(
        engine=engine,
        user_id=user.id,
        session_id=session_id,
        document_id=stored.config.document_ids[0],
        topic=question.topic,
        question_id=question_id,
        chunk_ids=chunk_ids,
        feedback=feedback,
        is_retry=stored.is_retry_session,
        confidence_level=payload.confidence_level,
    )

    return feedback


@router.post(
    "/{session_id}/retry-weak",
    response_model=SessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate fresh unseen questions for missed or skipped concepts",
)
async def retry_weak_concepts(
    session_id: str,
    request: Request,
    user: User = Depends(get_current_user),
    llm_headers: tuple[str | None, str | None, str | None] = Depends(llm_headers_dependency),
    settings: Settings = Depends(get_app_settings),
    index_store: DocumentIndexStore = Depends(get_index_store),
    session_store: SessionStore = Depends(get_session_store),
    engine: AsyncEngine = Depends(get_db_engine),
) -> SessionResponse:
    """Create a follow-up session with brand-new questions on weak topics."""
    stored = await _get_user_session(session_id, user.id, session_store, engine)

    weak_topics: list[str] = []
    previous_questions: list[str] = []
    for question in stored.questions:
        attempt = stored.attempts.get(question.question_id)
        if attempt is None or attempt.verdict != "correct" or attempt.hint_used:
            if question.topic not in weak_topics:
                weak_topics.append(question.topic)
            previous_questions.append(question.question)

    if not weak_topics:
        raise RecallError(
            code="NO_WEAK_CONCEPTS",
            message="All concepts in this session were answered correctly unaided.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    provider_hdr, key_hdr, model_hdr = llm_headers
    llm_config = resolve_llm_config(settings, provider_hdr, key_hdr, model_hdr)
    await check_and_consume_demo_quota(user, llm_config.is_byok, engine, settings)

    chat_model = getattr(request.app.state, "chat_model_override", None)
    if chat_model is None:
        chat_model = create_chat_model(config=llm_config, settings=settings)

    chunks = index_store.get_chunks(stored.config.document_ids)
    retry_questions = generate_retry_questions(
        weak_topics=weak_topics,
        previous_questions=previous_questions,
        chunks=chunks,
        config=stored.config,
        chat_model=chat_model,
    )
    retry_session = session_store.create(
        config=stored.config,
        questions=retry_questions,
        is_retry_session=True,
        user_id=user.id,
    )
    await _save_session_to_db(engine, retry_session)
    return to_public_session(retry_session)


@router.get(
    "/{session_id}/summary",
    response_model=SessionSummaryResponse,
    summary="Get deterministic session results and weak concepts",
)
async def get_session_summary(
    session_id: str,
    user: User = Depends(get_current_user),
    session_store: SessionStore = Depends(get_session_store),
    engine: AsyncEngine = Depends(get_db_engine),
) -> SessionSummaryResponse:
    """Compute counts, first-attempt accuracy, and weak topics for a session."""
    stored = await _get_user_session(session_id, user.id, session_store, engine)
    return build_session_summary(stored)
