"""Deterministic SM-2 / FSRS-lite spaced repetition scheduler."""

from datetime import datetime, timedelta, timezone

from app.db.models import ConceptSchedule
from app.schemas.assessment import PointResult
from app.services.revision.mastery import determine_mastery_state


def compute_next_schedule(
    schedule: ConceptSchedule,
    verdict: str,
    hint_used: bool,
    points: list[PointResult],
    confidence_level: int | None = None,
    is_retry: bool = False,
    now: datetime | None = None,
) -> ConceptSchedule:
    """Update a ConceptSchedule deterministically based on attempt outcome.

    High-confidence errors trigger a 12-hour critical misconception review.
    Same-session retries update immediate status without inflating long-term
    intervals until retention is proven in a later session.
    """
    current_time = now or datetime.now(timezone.utc)
    mastery_state, has_contradiction = determine_mastery_state(verdict, hint_used, points)

    if schedule.first_attempt_verdict is None:
        schedule.first_attempt_verdict = verdict

    schedule.last_verdict = verdict
    schedule.mastery_state = mastery_state
    schedule.attempt_count += 1
    schedule.last_reviewed_at = current_time

    if is_retry:
        # Keep interval conservative on immediate same-session retries.
        schedule.interval_hours = min(schedule.interval_hours, 24)
        schedule.next_review_at = current_time + timedelta(hours=schedule.interval_hours)
        return schedule

    high_confidence = confidence_level is not None and confidence_level >= 4
    low_confidence = confidence_level is not None and confidence_level <= 2

    if verdict in {"incorrect", "skipped", "needs_review"} or has_contradiction:
        schedule.streak = 0
        if high_confidence:
            schedule.misconception_flag = True
            schedule.ease_factor = max(1.3, schedule.ease_factor - 0.3)
            schedule.interval_hours = 12
        else:
            schedule.ease_factor = max(1.3, schedule.ease_factor - 0.2)
            schedule.interval_hours = 24
    elif verdict == "partial" or hint_used:
        schedule.misconception_flag = False
        schedule.interval_hours = 36
    elif low_confidence:
        schedule.misconception_flag = False
        schedule.streak = max(1, schedule.streak)
        schedule.interval_hours = 48
    else:
        schedule.misconception_flag = False
        schedule.streak += 1
        schedule.ease_factor = min(3.0, schedule.ease_factor + 0.1)
        if schedule.streak == 1:
            schedule.interval_hours = 24
        elif schedule.streak == 2:
            schedule.interval_hours = 72
        else:
            grown = int(schedule.interval_hours * schedule.ease_factor)
            schedule.interval_hours = min(grown, 30 * 24)

    schedule.next_review_at = current_time + timedelta(hours=schedule.interval_hours)
    return schedule
