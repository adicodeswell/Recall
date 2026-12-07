"""Unit tests for deterministic SM-2/FSRS-lite spaced repetition and mastery state."""

from datetime import datetime, timedelta

from app.db.models import ConceptSchedule
from app.schemas.assessment import PointResult
from app.services.revision.scheduler import compute_next_schedule


def test_spaced_repetition_progression_and_misconceptions() -> None:
    day0 = datetime(2026, 12, 1, 10, 0, 0)
    sched = ConceptSchedule(id="doc1::mutex", document_id="doc1", topic="Mutex")

    # 1. High-confidence misconception -> 12h critical review
    compute_next_schedule(
        sched,
        verdict="incorrect",
        hint_used=False,
        points=[PointResult(point_index=0, status="contradicted")],
        confidence_level=5,
        now=day0,
    )
    assert sched.mastery_state == "needs_review"
    assert sched.misconception_flag is True
    assert sched.interval_hours == 12
    assert sched.streak == 0
    assert sched.first_attempt_verdict == "incorrect"

    # 2. Same-session retry should stay conservative (<= 24h)
    compute_next_schedule(
        sched,
        verdict="correct",
        hint_used=False,
        points=[PointResult(point_index=0, status="met")],
        is_retry=True,
        now=day0 + timedelta(minutes=10),
    )
    assert sched.interval_hours <= 24
    assert sched.first_attempt_verdict == "incorrect"

    # 3. Delayed Day 1 -> Day 3 -> Day 7 progression on unaided correct answers
    day1 = day0 + timedelta(days=1)
    compute_next_schedule(
        sched,
        verdict="correct",
        hint_used=False,
        points=[PointResult(point_index=0, status="met")],
        confidence_level=4,
        now=day1,
    )
    assert sched.streak == 1
    assert sched.interval_hours == 24
    assert sched.misconception_flag is False

    day2 = day1 + timedelta(days=1)
    compute_next_schedule(
        sched,
        verdict="correct",
        hint_used=False,
        points=[PointResult(point_index=0, status="met")],
        confidence_level=4,
        now=day2,
    )
    assert sched.streak == 2
    assert sched.interval_hours == 72

    day5 = day2 + timedelta(days=3)
    compute_next_schedule(
        sched,
        verdict="correct",
        hint_used=False,
        points=[PointResult(point_index=0, status="met")],
        confidence_level=5,
        now=day5,
    )
    assert sched.streak == 3
    assert sched.interval_hours > 72
