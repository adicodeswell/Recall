"""SQLModel persistence tables for users, documents, chunks, sessions, and revisions."""

from datetime import datetime, timezone
from uuid import uuid4

from sqlmodel import Field, SQLModel


def utc_now() -> datetime:
    """Return the current timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class User(SQLModel, table=True):
    """Authenticated user account created via email/password or OAuth."""

    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    email: str = Field(index=True)
    name: str
    password_hash: str | None = None
    role: str = "user"
    avatar_url: str | None = None
    oauth_provider: str = Field(index=True)
    oauth_sub: str = Field(index=True)
    daily_demo_calls: int = 0
    demo_calls_reset_at: datetime = Field(default_factory=utc_now)
    created_at: datetime = Field(default_factory=utc_now)


class DocumentRecord(SQLModel, table=True):
    """Persisted metadata for an uploaded or pasted study document."""

    id: str = Field(primary_key=True)
    user_id: str = Field(index=True)
    source_name: str
    file_type: str
    subject_tag: str | None = None
    content_hash: str | None = Field(default=None, index=True)
    page_count: int
    chunk_count: int
    total_chars: int
    created_at: datetime = Field(default_factory=utc_now)


class ChunkRecord(SQLModel, table=True):
    """Persisted text chunk so vector indexes can be hydrated across restarts."""

    id: str = Field(primary_key=True)
    document_id: str = Field(index=True)
    user_id: str = Field(index=True)
    source_name: str
    page_index: int
    page_number: int
    char_offset: int
    char_count: int
    text: str


class SessionRecord(SQLModel, table=True):
    """Persisted practice session including hidden rubrics and recorded attempts."""

    id: str = Field(primary_key=True)
    user_id: str = Field(index=True)
    status: str = "active"
    config_json: str
    questions_json: str
    hints_used_json: str = "[]"
    attempts_json: str = "{}"
    insufficient_evidence_note: str | None = None
    processing_ms: int = 0
    is_retry_session: bool = False
    created_at: datetime = Field(default_factory=utc_now)


class ConceptSchedule(SQLModel, table=True):
    """Longitudinal spaced-repetition schedule and mastery state per user concept."""

    id: str = Field(primary_key=True)
    user_id: str = Field(index=True)
    document_id: str = Field(index=True)
    topic: str = Field(index=True)
    chunk_ids_json: str = "[]"
    mastery_state: str = "untested"
    first_attempt_verdict: str | None = None
    last_verdict: str | None = None
    streak: int = 0
    ease_factor: float = 2.5
    interval_hours: int = 24
    misconception_flag: bool = False
    attempt_count: int = 0
    last_reviewed_at: datetime | None = None
    next_review_at: datetime = Field(default_factory=utc_now, index=True)


class AttemptRecord(SQLModel, table=True):
    """Individual question attempt stored for analytics and honesty tracking."""

    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    user_id: str = Field(index=True)
    session_id: str = Field(index=True)
    question_id: str
    document_id: str = Field(index=True)
    topic: str
    verdict: str
    is_retry: bool = False
    hint_used: bool = False
    confidence_level: int | None = None
    created_at: datetime = Field(default_factory=utc_now)
