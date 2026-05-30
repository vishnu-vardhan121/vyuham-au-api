import re
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.db.models.interview_session import InterviewSession
from app.db.models.interview_turn import InterviewTurn
from app.db.models.user import User
from app.services.interview.interview_validation import (
    generate_interview_session_review,
    validate_interview_session_turns,
)
from app.services.interview.session_service import session_is_listable


def clean_question_text(value: str) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if not text:
        return ""

    text = re.sub(r"\*\*([^*]+)\*\*", "", text).strip()
    starters = (
        "can", "could", "would", "what", "why", "how", "when", "where",
        "tell", "explain", "describe", "walk", "please", "have", "do", "did", "are", "is",
    )
    starter_pattern = "|".join(starters)
    matches = re.findall(
        rf"(?:^|[.!?]\s+)((?:{starter_pattern})\b[^?]*\?)",
        text,
        flags=re.IGNORECASE,
    )
    if matches:
        return re.sub(r"\s+", " ", matches[-1]).strip()

    question_sentences = re.findall(r"([^.!?]*\?)", text)
    if question_sentences:
        return re.sub(r"\s+", " ", question_sentences[-1]).strip()

    return text[:4000]


def turn_marks(turn: InterviewTurn) -> float:
    score = int(max(0, min(100, turn.score or 0)))
    return round(score / 10, 1)


def session_marks(turns: list[InterviewTurn]) -> dict:
    total_questions = len(turns)
    answered_questions = len([turn for turn in turns if turn.answer_text])
    correct_answers = len([turn for turn in turns if turn.matched])
    total_marks = total_questions * 10
    marks_gained = round(sum(turn_marks(turn) for turn in turns), 1)
    return {
        "total_questions": total_questions,
        "answered_questions": answered_questions,
        "correct_answers": correct_answers,
        "total_marks": total_marks,
        "marks_gained": marks_gained,
    }


def serialize_turn(turn: InterviewTurn) -> dict:
    raw_validation = turn.raw_validation or {}
    return {
        "id": str(turn.id),
        "sequence": turn.sequence,
        "topic": turn.topic,
        "question": clean_question_text(turn.question_text),
        "answer": turn.answer_text,
        "status": turn.status,
        "matched": turn.matched,
        "score": turn.score,
        "marks_gained": turn_marks(turn),
        "total_marks": 10,
        "feedback": turn.feedback,
        "missing_keywords": turn.missing_keywords or [],
        "strengths": turn.strengths or [],
        "ideal_answer": raw_validation.get("ideal_answer", ""),
        "result_label": raw_validation.get(
            "result_label",
            "Correct" if turn.matched else ("Partial" if (turn.score or 0) >= 40 else "Incorrect"),
        )
        if turn.answer_text
        else "Pending",
        "asked_at": turn.asked_at,
        "answered_at": turn.answered_at,
        "created_at": turn.created_at,
        "updated_at": turn.updated_at,
    }


def serialize_session(
    session: InterviewSession,
    *,
    user: User | None = None,
    include_turns: bool = False,
) -> dict:
    turns = list(session.turns) if include_turns else []
    all_turns = list(session.turns)
    answered_turns = [turn for turn in turns if turn.answer_text] if include_turns else []
    marks = session_marks(all_turns)
    strengths: list[str] = []
    gaps: list[str] = []
    for turn in answered_turns:
        for item in turn.strengths or []:
            if item and item not in strengths:
                strengths.append(item)
        for item in turn.missing_keywords or []:
            if item and item not in gaps:
                gaps.append(item)

    owner = user or session.user
    payload = {
        "session_id": str(session.id),
        "user_name": owner.full_name if owner else "",
        "user_email": owner.email if owner else "",
        "interview_mode": session.interview_mode,
        "interview_topic": session.interview_topic,
        "interview_topic_description": session.interview_topic_description,
        "status": session.status,
        "review_status": session.review_status,
        "review_summary": session.review_summary,
        "review_payload": session.review_payload or {},
        "duration_seconds": session.duration_seconds,
        "completed_questions": session.completed_questions,
        "asked_questions": marks["total_questions"],
        "correct_answers": marks["correct_answers"],
        "marks_gained": marks["marks_gained"],
        "total_marks": marks["total_marks"],
        "average_score": session.average_score,
        "created_at": session.created_at,
        "finished_at": session.finished_at,
    }

    if include_turns:
        stored_review = session.review_payload or {}
        payload.update(
            {
                "turns": [serialize_turn(turn) for turn in turns],
                "review": {
                    "review_status": session.review_status,
                    "overall_review": session.review_summary,
                    "performance_level": stored_review.get("performance_level", ""),
                    "strengths": stored_review.get("strengths") or strengths[:6],
                    "technical_gaps": stored_review.get("technical_gaps") or gaps[:6],
                    "areas_to_improve": stored_review.get("areas_to_improve")
                    or gaps[:4]
                    or ["Add deeper examples", "Structure answers with trade-offs"],
                    "missed_topics": stored_review.get("missed_topics") or gaps[:6],
                    "communication_notes": stored_review.get("communication_notes")
                    or [
                        "Keep answers concise and example-driven",
                        "Close each answer with impact or result",
                    ],
                    "action_items": stored_review.get("action_items") or [],
                    "weak_questions": stored_review.get("weak_questions") or [],
                    "marks_summary": stored_review.get("marks_summary") or marks,
                },
            }
        )
    return payload


def save_turn(
    db: Session,
    *,
    session: InterviewSession,
    sequence: int,
    question: str,
    answer: str = "",
    topic: str = "",
    asked_at: datetime | None = None,
    answered_at: datetime | None = None,
) -> InterviewTurn:
    turn = db.scalar(
        select(InterviewTurn).where(
            InterviewTurn.session_id == session.id,
            InterviewTurn.sequence == sequence,
        )
    )
    cleaned_question = clean_question_text(question)
    cleaned_answer = answer or ""
    topic_value = (topic or session.interview_topic or "")[:120]

    if turn:
        turn.topic = topic_value
        turn.question_text = cleaned_question
        turn.answer_text = cleaned_answer
        turn.status = "pending"
        turn.matched = False
        turn.score = 0
        turn.feedback = ""
        turn.missing_keywords = []
        turn.strengths = []
        turn.raw_validation = {}
        turn.asked_at = asked_at or turn.asked_at
        turn.answered_at = answered_at or (datetime.now(UTC) if cleaned_answer else None)
    else:
        turn = InterviewTurn(
            session_id=session.id,
            sequence=sequence,
            topic=topic_value,
            question_text=cleaned_question,
            answer_text=cleaned_answer,
            status="pending",
            asked_at=asked_at,
            answered_at=answered_at or (datetime.now(UTC) if cleaned_answer else None),
        )
        db.add(turn)

    answered_count = db.scalar(
        select(func.count())
        .select_from(InterviewTurn)
        .where(
            InterviewTurn.session_id == session.id,
            InterviewTurn.answer_text != "",
        )
    ) or 0
    session.completed_questions = answered_count
    session.average_score = 0
    session.status = "in_progress"

    db.commit()
    db.refresh(turn)
    db.refresh(session)
    return turn


def count_session_turns(db: Session, session_id: UUID) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(InterviewTurn)
            .where(InterviewTurn.session_id == session_id)
        )
        or 0
    )


def finish_session(
    db: Session,
    *,
    session: InterviewSession,
    duration_seconds: int = 0,
) -> dict:
    db.refresh(session, attribute_names=["turns"])
    validation_summary = validate_interview_session_turns(db, session)
    turns = validation_summary["turns"]
    review_payload = generate_interview_session_review(
        turns,
        topic=session.interview_topic,
        duration_seconds=duration_seconds,
    )

    session.status = "completed"
    session.duration_seconds = duration_seconds
    session.completed_questions = validation_summary["answered_questions"]
    session.average_score = validation_summary["average_score"]
    session.review_status = review_payload.get("review_status", "completed")
    session.review_summary = review_payload.get("overall_review", "")
    session.review_payload = review_payload
    session.finished_at = datetime.now(UTC)

    db.commit()
    db.refresh(session)

    marks = session_marks(turns)
    return {
        "session_id": str(session.id),
        "status": session.status,
        "review_status": session.review_status,
        "review_summary": session.review_summary,
        "review_payload": session.review_payload,
        "duration_seconds": session.duration_seconds,
        "completed_questions": session.completed_questions,
        "asked_questions": marks["total_questions"],
        "correct_answers": marks["correct_answers"],
        "marks_gained": marks["marks_gained"],
        "total_marks": marks["total_marks"],
        "average_score": session.average_score,
        "finished_at": session.finished_at,
        "turns": [serialize_turn(turn) for turn in turns],
    }


def list_user_sessions(
    db: Session,
    *,
    user_id: UUID,
    limit: int = 8,
    offset: int = 0,
) -> dict:
    all_sessions = db.scalars(
        select(InterviewSession)
        .where(InterviewSession.user_id == user_id)
        .options(selectinload(InterviewSession.turns), selectinload(InterviewSession.user))
        .order_by(InterviewSession.created_at.desc())
    ).all()

    meaningful = [session for session in all_sessions if session_is_listable(session)]
    total = len(meaningful)
    page = meaningful[offset : offset + limit]

    user = page[0].user if page else db.get(User, user_id)
    completed_reviews = sum(
        1 for session in meaningful if session.review_status == "completed"
    )
    incomplete_reviews = sum(
        1 for session in meaningful if session.review_status == "not_completed"
    )
    reviewed = [session for session in meaningful if session.review_status]
    lifetime_average_score = (
        int(
            round(
                sum(session.average_score or 0 for session in reviewed) / len(reviewed)
            )
        )
        if reviewed
        else 0
    )

    serialized = [serialize_session(session, user=user) for session in page]
    return {
        "user_name": user.full_name if user else "",
        "user_email": user.email if user else "",
        "sessions": serialized,
        "history": {
            "count": len(serialized),
            "limit": limit,
            "offset": offset,
            "has_more": offset + len(serialized) < total,
            "total_available": total,
        },
        "stats": {
            "total_interviews": total,
            "lifetime_total_interviews": total,
            "loaded_interviews": len(serialized),
            "completed_reviews": completed_reviews,
            "incomplete_reviews": incomplete_reviews,
            "average_score": lifetime_average_score,
            "lifetime_average_score": lifetime_average_score,
        },
    }


def get_session_detail(
    db: Session,
    *,
    session_id: UUID,
    user_id: UUID,
) -> dict | None:
    session = db.scalar(
        select(InterviewSession)
        .where(
            InterviewSession.id == session_id,
            InterviewSession.user_id == user_id,
        )
        .options(selectinload(InterviewSession.turns), selectinload(InterviewSession.user))
    )
    if not session:
        return None
    return serialize_session(session, user=session.user, include_turns=True)
