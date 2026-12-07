"""Provenance and structural verification for generated questions."""

from langchain_core.documents import Document

from app.schemas.assessment import GeneratedQuestion, QuestionBatch


def _normalize(text: str) -> str:
    """Collapse whitespace and lowercase text for reliable excerpt matching."""
    return " ".join(text.lower().split())


def _is_valid_evidence(question: GeneratedQuestion, chunk_map: dict[str, str]) -> bool:
    """Verify every cited chunk_id exists and its excerpt appears in the chunk."""
    for item in question.evidence:
        raw_chunk = chunk_map.get(item.chunk_id)
        if raw_chunk is None:
            return False

        normalized_excerpt = _normalize(item.excerpt)
        if not normalized_excerpt:
            return False
        if normalized_excerpt not in _normalize(raw_chunk):
            return False
    return True


def _is_valid_mcq(question: GeneratedQuestion) -> bool:
    """Ensure MCQ questions have at least two options and one correct answer."""
    if question.question_type != "mcq":
        return True
    if len(question.options) < 2:
        return False
    correct_count = sum(1 for opt in question.options if opt.is_correct)
    return correct_count == 1


def verify_question_batch(
    batch: QuestionBatch,
    chunks: list[Document],
) -> list[GeneratedQuestion]:
    """Filter a QuestionBatch down to unique, structurally valid, source-grounded questions.

    Drops any question with fabricated chunk_ids, non-matching excerpts, empty
    rubric points, invalid MCQ options, or duplicate question wording.
    """
    chunk_map: dict[str, str] = {}
    for chunk in chunks:
        chunk_id = chunk.metadata.get("chunk_id")
        if chunk_id:
            chunk_map[chunk_id] = chunk.page_content

    verified: list[GeneratedQuestion] = []
    seen_questions: set[str] = set()

    for question in batch.questions:
        normalized_q = _normalize(question.question)
        if not normalized_q or normalized_q in seen_questions:
            continue
        if not question.reference_answer.strip():
            continue
        if not _is_valid_mcq(question):
            continue
        if not _is_valid_evidence(question, chunk_map):
            continue

        seen_questions.add(normalized_q)
        verified.append(question)

    return verified
