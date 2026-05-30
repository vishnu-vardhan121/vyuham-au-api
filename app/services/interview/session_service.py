import re
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models.interview_session import InterviewSession
from app.db.models.interview_turn import InterviewTurn
from app.db.models.user import User

RESUMABLE_SESSION_WINDOW = timedelta(hours=2)


def create_session(
    db: Session,
    *,
    user: User,
    interview_mode: str,
    interview_topic: str,
    interview_topic_description: str,
) -> InterviewSession:
    session = InterviewSession(
        user_id=user.id,
        interview_mode=interview_mode or "topic",
        interview_topic=interview_topic or "",
        interview_topic_description=interview_topic_description or "",
        status="started",
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def get_session_for_user(
    db: Session, *, session_id: uuid.UUID, user_id: uuid.UUID
) -> InterviewSession | None:
    return db.scalar(
        select(InterviewSession).where(
            InterviewSession.id == session_id,
            InterviewSession.user_id == user_id,
        )
    )


def get_resumable_session(
    db: Session,
    *,
    user_id: uuid.UUID,
    interview_topic: str,
    interview_mode: str,
) -> InterviewSession | None:
    """Reuse a recent empty session instead of creating duplicates on every token call."""
    topic = (interview_topic or "").strip()
    if not topic:
        return None

    cutoff = datetime.now(UTC) - RESUMABLE_SESSION_WINDOW
    candidates = db.scalars(
        select(InterviewSession)
        .where(
            InterviewSession.user_id == user_id,
            InterviewSession.interview_topic == topic,
            InterviewSession.interview_mode == (interview_mode or "topic"),
            InterviewSession.status.in_(("started", "in_progress")),
            InterviewSession.duration_seconds == 0,
            InterviewSession.created_at >= cutoff,
        )
        .order_by(InterviewSession.created_at.desc())
        .limit(5)
    ).all()

    for session in candidates:
        turn_count = db.scalar(
            select(func.count())
            .select_from(InterviewTurn)
            .where(InterviewTurn.session_id == session.id)
        )
        if not turn_count:
            return session
    return None


def session_is_listable(session: InterviewSession) -> bool:
    """Hide token-only rows that never became a real interview."""
    if session.status == "completed":
        return True
    if (session.duration_seconds or 0) > 0:
        return True
    if (session.completed_questions or 0) > 0:
        return True
    if session.turns:
        return True
    return False


def _clean_question_text(value: str) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    return text


def _normalized_question_key(value: str) -> str:
    text = _clean_question_text(value).lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def get_previous_questions(
    db: Session,
    *,
    user_id: uuid.UUID,
    interview_topic: str,
    limit: int = 120,
) -> list[str]:
    topic = (interview_topic or "").strip()
    if not topic:
        return []

    rows = db.scalars(
        select(InterviewTurn.question_text)
        .join(InterviewSession, InterviewTurn.session_id == InterviewSession.id)
        .where(
            InterviewSession.user_id == user_id,
            InterviewSession.interview_topic.ilike(topic),
            InterviewTurn.sequence > 2,
            InterviewTurn.question_text != "",
        )
        .order_by(InterviewTurn.created_at.desc())
        .limit(max(limit * 3, limit))
    ).all()

    seen: set[str] = set()
    previous_questions: list[str] = []
    for question in rows:
        cleaned = _clean_question_text(question)
        key = _normalized_question_key(cleaned)
        if not key or key in seen:
            continue
        seen.add(key)
        previous_questions.append(cleaned)
        if len(previous_questions) >= limit:
            break

    previous_questions.reverse()
    return previous_questions
