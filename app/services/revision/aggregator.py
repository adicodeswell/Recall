"""Deterministic session summary and longitudinal revision analytics."""

from datetime import datetime, timedelta, timezone

from app.db.models import AttemptRecord, ConceptSchedule
from app.schemas.revision import DueConceptItem, RevisionAnalyticsResponse, ScheduleDayItem
from app.schemas.session import SessionSummaryResponse
from app.services.revision.mastery import determine_mastery_state
from app.services.session_store import StoredSession


def build_session_summary(stored: StoredSession) -> SessionSummaryResponse:
    """Compute deterministic verdict counts, accuracy, and weak topics for a session."""
    counts = {
        "correct": 0,
        "partial": 0,
        "incorrect": 0,
        "skipped": 0,
        "needs_review": 0,
    }
    weak_topics: list[str] = []
    concept_statuses: dict[str, str] = {}
    first_correct = 0
    first_total = 0

    for question in stored.questions:
        attempt = stored.attempts.get(question.question_id)
        if attempt is None:
            concept_statuses[question.topic] = "untested"
            continue

        verdict = attempt.verdict
        if verdict in counts:
            counts[verdict] += 1

        if not attempt.is_retry:
            first_total += 1
            if verdict == "correct":
                first_correct += 1

        mastery, _ = determine_mastery_state(verdict, attempt.hint_used, attempt.points)
        concept_statuses[question.topic] = mastery
        if mastery != "demonstrated" and question.topic not in weak_topics:
            weak_topics.append(question.topic)

    accuracy = round(first_correct / first_total, 3) if first_total > 0 else 0.0
    return SessionSummaryResponse(
        session_id=stored.session_id,
        total_questions=len(stored.questions),
        correct=counts["correct"],
        partial=counts["partial"],
        incorrect=counts["incorrect"],
        skipped=counts["skipped"],
        needs_review=counts["needs_review"],
        first_attempt_accuracy=accuracy,
        weak_topics=weak_topics,
        concept_statuses=concept_statuses,
    )


def build_due_items(
    schedules: list[ConceptSchedule],
    now: datetime | None = None,
) -> list[DueConceptItem]:
    """Return due or overdue concepts sorted by misconception flag and urgency."""
    current_time = now or datetime.now(timezone.utc)
    due: list[DueConceptItem] = []

    for item in schedules:
        review_at = item.next_review_at
        if review_at.tzinfo is None:
            review_at = review_at.replace(tzinfo=timezone.utc)
        if review_at <= current_time:
            overdue = (current_time - review_at).total_seconds() / 3600.0
            due.append(
                DueConceptItem(
                    concept_id=item.id,
                    document_id=item.document_id,
                    topic=item.topic,
                    mastery_state=item.mastery_state,
                    misconception_flag=item.misconception_flag,
                    streak=item.streak,
                    last_verdict=item.last_verdict,
                    next_review_at=item.next_review_at,
                    overdue_hours=round(overdue, 2),
                )
            )

    def sort_key(entry: DueConceptItem) -> tuple[int, float]:
        priority = 0 if entry.misconception_flag else 1
        return (priority, -entry.overdue_hours)

    due.sort(key=sort_key)
    return due


def build_schedule_calendar(
    schedules: list[ConceptSchedule],
    days: int = 14,
    now: datetime | None = None,
) -> list[ScheduleDayItem]:
    """Group upcoming concept reviews by calendar date for the next N days."""
    current_date = (now or datetime.now(timezone.utc)).date()
    end_date = current_date + timedelta(days=days)
    buckets: dict[str, list[str]] = {}

    for item in schedules:
        review_date = item.next_review_at.date()
        if review_date < current_date:
            review_date = current_date
        if review_date <= end_date:
            key = review_date.isoformat()
            buckets.setdefault(key, []).append(item.topic)

    calendar: list[ScheduleDayItem] = []
    for date_key in sorted(buckets.keys()):
        topics = buckets[date_key]
        calendar.append(ScheduleDayItem(date=date_key, due_count=len(topics), topics=topics))
    return calendar


def build_analytics(
    schedules: list[ConceptSchedule],
    attempts: list[AttemptRecord],
) -> RevisionAnalyticsResponse:
    """Compute longitudinal concept mastery and misconception statistics."""
    states = {"demonstrated": 0, "partially_demonstrated": 0, "needs_review": 0, "untested": 0}
    misconceptions: list[str] = []

    for item in schedules:
        if item.mastery_state in states:
            states[item.mastery_state] += 1
        if item.misconception_flag:
            misconceptions.append(item.topic)

    first_attempts = [a for a in attempts if not a.is_retry]
    first_correct = sum(1 for a in first_attempts if a.verdict == "correct")
    accuracy = round(first_correct / len(first_attempts), 3) if first_attempts else 0.0

    return RevisionAnalyticsResponse(
        total_concepts=len(schedules),
        demonstrated=states["demonstrated"],
        partially_demonstrated=states["partially_demonstrated"],
        needs_review=states["needs_review"],
        untested=states["untested"],
        misconception_count=len(misconceptions),
        total_attempts=len(attempts),
        first_attempt_accuracy=accuracy,
        recurring_misconceptions=misconceptions,
    )
