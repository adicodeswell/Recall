"""Session configuration and public session state schemas."""

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.assessment import PublicQuestion

AssessmentMode = Literal["free_text", "mcq", "hybrid", "paired", "rapid_fire"]
DepthFocus = Literal["conceptual", "application", "comparison", "mixed"]
DifficultyLevel = Literal["easy", "medium", "hard", "mixed"]
GradingStrictness = Literal["lenient", "standard", "interview_strict"]


class SessionConfigRequest(BaseModel):
    """User-configurable options for creating a diagnostic revision session."""

    document_ids: list[str] = Field(min_length=1)
    topic: str | None = None
    assessment_mode: AssessmentMode = "free_text"
    depth_focus: DepthFocus = "mixed"
    difficulty: DifficultyLevel = "mixed"
    question_count: int = Field(default=5, ge=1, le=20)
    strictness: GradingStrictness = "standard"
    allow_hints: bool = True
    require_confidence_rating: bool = False
    timed_seconds_per_question: int | None = Field(default=None, ge=15, le=600)


class SessionResponse(BaseModel):
    """Public session state returned to the client with hidden rubrics stripped."""

    session_id: str
    status: Literal["active", "completed"]
    config: SessionConfigRequest
    total_questions: int
    insufficient_evidence_note: str | None = None
    processing_ms: int = 0
    questions: list[PublicQuestion]


class SessionSummaryResponse(BaseModel):
    """Deterministic session summary computed from recorded attempts."""

    session_id: str
    total_questions: int
    correct: int
    partial: int
    incorrect: int
    skipped: int
    needs_review: int
    first_attempt_accuracy: float
    weak_topics: list[str]
    concept_statuses: dict[str, str]
