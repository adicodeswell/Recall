"""Spaced-repetition due queue, schedule calendar, quick-session, and analytics endpoints."""

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncEngine
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.api.v1.documents import get_index_store
from app.api.v1.sessions import _save_session_to_db, get_session_store
from app.core.auth import check_and_consume_demo_quota, get_current_user
from app.core.config import Settings, get_app_settings
from app.core.exceptions import RecallError
from app.core.security import llm_headers_dependency, resolve_llm_config
from app.db.database import get_db_engine
from app.db.models import AttemptRecord, ConceptSchedule, User
from app.schemas.revision import (
    DueConceptItem,
    QuickRevisionRequest,
    RevisionAnalyticsResponse,
    ScheduleDayItem,
)
from app.schemas.session import SessionConfigRequest, SessionResponse
from app.services.ai.generator import generate_retry_questions
from app.services.ai.llm_factory import create_chat_model
from app.services.retrieval.vector_store import DocumentIndexStore
from app.services.revision.aggregator import (
    build_analytics,
    build_due_items,
    build_schedule_calendar,
)
from app.services.session_store import SessionStore, to_public_session

router = APIRouter(prefix="/revisions", tags=["revisions"])


@router.get(
    "/due",
    response_model=list[DueConceptItem],
    summary="List concepts due or overdue for spaced revision",
)
async def get_due_revisions(
    user: User = Depends(get_current_user),
    engine: AsyncEngine = Depends(get_db_engine),
) -> list[DueConceptItem]:
    """Return the user's due concepts sorted by critical misconceptions and urgency."""
    async with AsyncSession(engine, expire_on_commit=False) as db:
        result = await db.exec(
            select(ConceptSchedule).where(ConceptSchedule.user_id == user.id)
        )
        schedules = list(result.all())
    return build_due_items(schedules)


@router.get(
    "/schedule",
    response_model=list[ScheduleDayItem],
    summary="Forecast upcoming revision workload over the next N days",
)
async def get_revision_schedule(
    days: int = Query(default=14, ge=1, le=60),
    user: User = Depends(get_current_user),
    engine: AsyncEngine = Depends(get_db_engine),
) -> list[ScheduleDayItem]:
    """Return a day-by-day calendar of the user's scheduled concept reviews."""
    async with AsyncSession(engine, expire_on_commit=False) as db:
        result = await db.exec(
            select(ConceptSchedule).where(ConceptSchedule.user_id == user.id)
        )
        schedules = list(result.all())
    return build_schedule_calendar(schedules, days=days)


@router.post(
    "/quick-session",
    response_model=SessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Launch a fresh revision session from the top due concepts",
)
async def start_quick_revision_session(
    payload: QuickRevisionRequest,
    request: Request,
    user: User = Depends(get_current_user),
    llm_headers: tuple[str | None, str | None, str | None] = Depends(llm_headers_dependency),
    settings: Settings = Depends(get_app_settings),
    index_store: DocumentIndexStore = Depends(get_index_store),
    session_store: SessionStore = Depends(get_session_store),
    engine: AsyncEngine = Depends(get_db_engine),
) -> SessionResponse:
    """Gather chunks for top due concepts and generate fresh unseen questions."""
    async with AsyncSession(engine, expire_on_commit=False) as db:
        result = await db.exec(
            select(ConceptSchedule).where(ConceptSchedule.user_id == user.id)
        )
        schedules = list(result.all())

    due_items = build_due_items(schedules)[: payload.limit]
    if not due_items:
        raise RecallError(
            code="NO_DUE_REVISIONS",
            message="No concepts are currently due for revision.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    doc_ids = list({item.document_id for item in due_items})
    topics = [item.topic for item in due_items]
    chunks = index_store.get_chunks(doc_ids)
    if not chunks:
        raise RecallError(
            code="DOCUMENT_NOT_FOUND",
            message="Source chunks for due concepts were not found. Please re-ingest the document.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    provider_hdr, key_hdr, model_hdr = llm_headers
    llm_config = resolve_llm_config(settings, provider_hdr, key_hdr, model_hdr)
    await check_and_consume_demo_quota(user, llm_config.is_byok, engine, settings)

    chat_model = getattr(request.app.state, "chat_model_override", None)
    if chat_model is None:
        chat_model = create_chat_model(config=llm_config, settings=settings)

    session_config = SessionConfigRequest(
        document_ids=doc_ids,
        topic=", ".join(topics),
        assessment_mode=payload.assessment_mode,
        question_count=len(due_items),
        strictness=payload.strictness,  # type: ignore[arg-type]
    )
    questions = generate_retry_questions(
        weak_topics=topics,
        previous_questions=[],
        chunks=chunks,
        config=session_config,
        chat_model=chat_model,
    )
    stored = session_store.create(
        config=session_config,
        questions=questions,
        user_id=user.id,
    )
    await _save_session_to_db(engine, stored)
    return to_public_session(stored)


@router.get(
    "/analytics",
    response_model=RevisionAnalyticsResponse,
    summary="Get longitudinal concept mastery and misconception analytics",
)
async def get_revision_analytics(
    user: User = Depends(get_current_user),
    engine: AsyncEngine = Depends(get_db_engine),
) -> RevisionAnalyticsResponse:
    """Return concept mastery distribution and first-attempt accuracy for the user."""
    async with AsyncSession(engine, expire_on_commit=False) as db:
        sched_result = await db.exec(
            select(ConceptSchedule).where(ConceptSchedule.user_id == user.id)
        )
        attempt_result = await db.exec(
            select(AttemptRecord).where(AttemptRecord.user_id == user.id)
        )
        schedules = list(sched_result.all())
        attempts = list(attempt_result.all())
    return build_analytics(schedules, attempts)
