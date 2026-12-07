"""Concept mastery state transitions for honest learning progress."""

from app.schemas.assessment import PointResult


def determine_mastery_state(
    verdict: str,
    hint_used: bool,
    points: list[PointResult],
) -> tuple[str, bool]:
    """Map an attempt verdict and rubric points to a mastery state and misconception flag.

    Returns (mastery_state, has_contradiction). Contradictions or incorrect/skipped
    answers mark the concept as needs_review.
    """
    has_contradiction = any(point.status == "contradicted" for point in points)

    if verdict in {"incorrect", "skipped", "needs_review"} or has_contradiction:
        return "needs_review", has_contradiction
    if verdict == "partial" or (verdict == "correct" and hint_used):
        return "partially_demonstrated", False
    if verdict == "correct":
        return "demonstrated", False
    return "needs_review", False
