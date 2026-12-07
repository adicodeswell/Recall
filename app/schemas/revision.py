"""Schemas for spaced-repetition due queues, schedules, and analytics."""

from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.session import AssessmentMode


class DueConceptItem(BaseModel):
    """A concept due for revision, ordered by urgency."""

    concept_id: str
    document_id: str
    topic: str
    mastery_state: str
    misconception_flag: bool
    streak: int
    last_verdict: str | None
    next_review_at: datetime
    overdue_hours: float


class ScheduleDayItem(BaseModel):
    """Forecast of concepts scheduled for review on a specific date."""

    date: str
    due_count: int
    topics: list[str]


class QuickRevisionRequest(BaseModel):
    """Options for launching a one-click session from due concepts."""

    limit: int = Field(default=5, ge=1, le=15)
    assessment_mode: AssessmentMode = "free_text"
    strictness: str = "standard"


class RevisionAnalyticsResponse(BaseModel):
    """Longitudinal mastery and misconception summary across all concepts."""

    total_concepts: int
    demonstrated: int
    partially_demonstrated: int
    needs_review: int
    untested: int
    misconception_count: int
    total_attempts: int
    first_attempt_accuracy: float
    recurring_misconceptions: list[str]
