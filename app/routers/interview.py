from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, status

from app.core.deps import CurrentUserDep, DbDep
from app.schemas.interview import (
    InterviewConfigResponse,
    InterviewFinishRequest,
    InterviewFinishResponse,
    InterviewLiveConfig,
    InterviewTokenRequest,
    InterviewTokenResponse,
    InterviewTurnRequest,
    InterviewTurnResponse,
)
from app.services.interview.gemini_live import create_constrained_token, get_live_config
from app.services.interview.review_service import (
    count_session_turns,
    finish_session,
    get_session_detail,
    list_user_sessions,
    save_turn,
    serialize_turn,
)
from app.services.interview.session_service import (
    create_session,
    get_previous_questions,
    get_resumable_session,
    get_session_for_user,
)

router = APIRouter(prefix="/interview", tags=["interview"])


def _require_session(db, session_id: UUID, user_id: UUID):
    session = get_session_for_user(db, session_id=session_id, user_id=user_id)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Interview session not found",
        )
    return session


@router.get("/config", response_model=InterviewConfigResponse)
def interview_config():
    return InterviewConfigResponse(
        config=InterviewLiveConfig.model_validate(get_live_config())
    )


@router.get("/sessions")
def interview_sessions(
    db: DbDep,
    current_user: CurrentUserDep,
    limit: int = Query(default=8, ge=1, le=25),
    offset: int = Query(default=0, ge=0),
):
    return list_user_sessions(
        db,
        user_id=current_user.id,
        limit=limit,
        offset=offset,
    )


@router.get("/sessions/{session_id}")
def interview_session_detail(
    session_id: UUID,
    db: DbDep,
    current_user: CurrentUserDep,
):
    detail = get_session_detail(
        db,
        session_id=session_id,
        user_id=current_user.id,
    )
    if not detail:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Interview session not found",
        )
    return detail


@router.post("/token", response_model=InterviewTokenResponse)
def provision_token(
    body: InterviewTokenRequest,
    db: DbDep,
    current_user: CurrentUserDep,
):
    reconnect = body.reconnect or body.session_id is not None
    interview_topic = body.interview_topic
    interview_topic_description = body.interview_topic_description
    interview_mode = body.interview_mode or "topic"
    existing_session = None

    if reconnect:
        if not body.session_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="session_id is required when reconnecting",
            )
        existing_session = get_session_for_user(
            db,
            session_id=body.session_id,
            user_id=current_user.id,
        )
        if not existing_session:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Interview session not found",
            )
        interview_topic = existing_session.interview_topic or interview_topic
        interview_topic_description = (
            existing_session.interview_topic_description
            or interview_topic_description
        )
        interview_mode = existing_session.interview_mode or interview_mode
    elif not interview_topic.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="interview_topic is required for a new session",
        )

    previous_questions = get_previous_questions(
        db,
        user_id=current_user.id,
        interview_topic=interview_topic,
    )

    try:
        token_result = create_constrained_token(
            resume_text=body.resume_text,
            voice_name=body.voice_name,
            interview_topic=interview_topic,
            interview_topic_description=interview_topic_description,
            interview_mode=interview_mode,
            previous_questions=previous_questions,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Token creation failed: {exc}",
        ) from exc

    session = (
        existing_session
        or get_resumable_session(
            db,
            user_id=current_user.id,
            interview_topic=interview_topic,
            interview_mode=interview_mode,
        )
        or create_session(
            db,
            user=current_user,
            interview_mode=interview_mode,
            interview_topic=interview_topic,
            interview_topic_description=interview_topic_description,
        )
    )

    return InterviewTokenResponse(
        token=token_result["token"],
        expire_time=token_result["expire_time"],
        model=token_result["model"],
        client_config=InterviewLiveConfig.model_validate(token_result["client_config"]),
        session_id=session.id,
        user_name=current_user.full_name,
        interview_topic=session.interview_topic,
        interview_mode=session.interview_mode,
        previous_questions_count=len(previous_questions),
        reconnected=reconnect,
    )


@router.post(
    "/sessions/{session_id}/turns",
    response_model=InterviewTurnResponse,
)
def save_interview_turn(
    session_id: UUID,
    body: InterviewTurnRequest,
    db: DbDep,
    current_user: CurrentUserDep,
):
    session = _require_session(db, session_id, current_user.id)
    turn = save_turn(
        db,
        session=session,
        sequence=body.sequence,
        question=body.question,
        answer=body.answer,
        topic=body.topic,
        asked_at=body.asked_at,
        answered_at=body.answered_at,
    )
    all_turns = count_session_turns(db, session_id)
    serialized = serialize_turn(turn)
    return InterviewTurnResponse(
        id=serialized["id"],
        session_id=str(session_id),
        sequence=turn.sequence,
        question=serialized["question"],
        answer=turn.answer_text,
        status=turn.status,
        matched=turn.matched,
        score=turn.score,
        marks_gained=serialized["marks_gained"],
        feedback=turn.feedback,
        missing_keywords=turn.missing_keywords or [],
        strengths=turn.strengths or [],
        asked_questions=all_turns,
    )


@router.post(
    "/sessions/{session_id}/finish",
    response_model=InterviewFinishResponse,
)
def finish_interview(
    session_id: UUID,
    body: InterviewFinishRequest,
    db: DbDep,
    current_user: CurrentUserDep,
):
    session = _require_session(db, session_id, current_user.id)
    result = finish_session(
        db,
        session=session,
        duration_seconds=body.duration_seconds,
    )
    return InterviewFinishResponse.model_validate(result)
