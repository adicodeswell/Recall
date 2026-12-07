"""Internal AI schemas and public zero-leakage question schemas."""

from typing import Literal

from pydantic import BaseModel, Field


class EvidenceItem(BaseModel):
    """Citation linking a question or rubric point to a retrieved chunk."""

    chunk_id: str
    excerpt: str


class MCQOption(BaseModel):
    """Internal MCQ choice including correctness and misconception explanation."""

    option_id: str
    text: str
    is_correct: bool = False
    misconception_reason: str = ""


class GeneratedQuestion(BaseModel):
    """Internal generated question with hidden rubric and source evidence."""

    question_id: str = ""
    question: str
    topic: str
    question_type: Literal["free_text", "mcq"] = "free_text"
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    reference_answer: str
    key_points: list[str] = Field(min_length=1)
    options: list[MCQOption] = Field(default_factory=list)
    evidence: list[EvidenceItem] = Field(min_length=1)


class QuestionBatch(BaseModel):
    """Structured output returned by the question-generation LLM call."""

    questions: list[GeneratedQuestion] = Field(default_factory=list)
    insufficient_evidence_note: str | None = None


class PublicMCQOption(BaseModel):
    """Public MCQ option shown to the learner without revealing the answer."""

    option_id: str
    text: str


class PublicQuestion(BaseModel):
    """Public question payload delivered before submission (no rubric or evidence)."""

    question_id: str
    index: int
    topic: str
    question_type: Literal["free_text", "mcq"]
    difficulty: Literal["easy", "medium", "hard"]
    question: str
    options: list[PublicMCQOption] = Field(default_factory=list)


class PointResult(BaseModel):
    """Evaluation status of one expected rubric key point."""

    point_index: int
    status: Literal["met", "missing", "contradicted", "unclear"]


class LLMGradeOutput(BaseModel):
    """Structured rubric evaluation returned by the grading LLM."""

    verdict: Literal["correct", "partial", "incorrect", "needs_review"]
    points: list[PointResult] = Field(default_factory=list)
    explanation: str
    improvement: str


class AnswerSubmitRequest(BaseModel):
    """Student answer submission for free-text, MCQ, or skipped questions."""

    answer_text: str | None = None
    selected_option_id: str | None = None
    is_skipped: bool = False
    confidence_level: int | None = Field(default=None, ge=1, le=5)


class SourceCitation(BaseModel):
    """Verified source reference resolved from stored chunk metadata."""

    chunk_id: str
    source_name: str
    page_number: int
    excerpt: str


class FeedbackResponse(BaseModel):
    """Diagnostic feedback returned after evaluating an attempt."""

    question_id: str
    verdict: Literal["correct", "partial", "incorrect", "needs_review", "skipped"]
    points: list[PointResult] = Field(default_factory=list)
    explanation: str
    improvement: str
    reference_answer: str
    hint_used: bool = False
    citations: list[SourceCitation] = Field(default_factory=list)
    processing_ms: int = 0


class HintResponse(BaseModel):
    """Non-spoiling hint returned when the student asks for help."""

    question_id: str
    hint: str
    hint_used: bool = True
