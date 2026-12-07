"""In-memory session store and public zero-leakage projection helpers."""

from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field

from app.schemas.assessment import (
    GeneratedQuestion,
    PointResult,
    PublicMCQOption,
    PublicQuestion,
)
from app.schemas.session import SessionConfigRequest, SessionResponse


class StoredAttempt(BaseModel):
    """Recorded grading outcome for one question inside a session."""

    question_id: str
    topic: str
    verdict: str
    points: list[PointResult] = Field(default_factory=list)
    hint_used: bool = False
    is_retry: bool = False
    confidence_level: int | None = None


class StoredSession(BaseModel):
    """Internal session record containing hidden rubrics, hints, and attempts."""

    session_id: str
    user_id: str = ""
    status: Literal["active", "completed"] = "active"
    config: SessionConfigRequest
    insufficient_evidence_note: str | None = None
    processing_ms: int = 0
    is_retry_session: bool = False
    questions: list[GeneratedQuestion]
    hints_used: set[str] = Field(default_factory=set)
    attempts: dict[str, StoredAttempt] = Field(default_factory=dict)


def to_public_session(stored: StoredSession) -> SessionResponse:
    """Convert an internal StoredSession into a public SessionResponse.

    Strips reference_answer, key_points, evidence, and MCQ correctness flags
    so hidden grading criteria are never exposed before submission.
    """
    public_questions: list[PublicQuestion] = []
    for index, item in enumerate(stored.questions):
        public_options: list[PublicMCQOption] = []
        for opt in item.options:
            public_options.append(PublicMCQOption(option_id=opt.option_id, text=opt.text))

        public_questions.append(
            PublicQuestion(
                question_id=item.question_id,
                index=index,
                topic=item.topic,
                question_type=item.question_type,
                difficulty=item.difficulty,
                question=item.question,
                options=public_options,
            )
        )

    return SessionResponse(
        session_id=stored.session_id,
        status=stored.status,
        config=stored.config,
        total_questions=len(public_questions),
        insufficient_evidence_note=stored.insufficient_evidence_note,
        processing_ms=stored.processing_ms,
        questions=public_questions,
    )


class SessionStore:
    """Simple in-memory store for active practice sessions."""

    def __init__(self) -> None:
        """Initialize an empty session lookup map."""
        self._sessions: dict[str, StoredSession] = {}

    def create(
        self,
        config: SessionConfigRequest,
        questions: list[GeneratedQuestion],
        insufficient_evidence_note: str | None = None,
        processing_ms: int = 0,
        is_retry_session: bool = False,
        user_id: str = "",
    ) -> StoredSession:
        """Persist a new session with a generated session_id."""
        session = StoredSession(
            session_id=str(uuid4()),
            user_id=user_id,
            config=config,
            insufficient_evidence_note=insufficient_evidence_note,
            processing_ms=processing_ms,
            is_retry_session=is_retry_session,
            questions=questions,
        )
        self._sessions[session.session_id] = session
        return session

    def get(self, session_id: str, user_id: str | None = None) -> StoredSession | None:
        """Return a stored session by ID if it exists and belongs to user_id."""
        stored = self._sessions.get(session_id)
        if stored is None:
            return None
        if user_id is not None and stored.user_id != user_id:
            return None
        return stored

    def find_question(
        self,
        session_id: str,
        question_id: str,
        user_id: str | None = None,
    ) -> tuple[StoredSession | None, GeneratedQuestion | None]:
        """Look up both a session and a specific question inside it."""
        stored = self.get(session_id, user_id=user_id)
        if stored is None:
            return None, None
        for question in stored.questions:
            if question.question_id == question_id:
                return stored, question
        return stored, None
