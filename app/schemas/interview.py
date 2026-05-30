from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class InterviewTokenRequest(BaseModel):
    resume_text: str = Field(default="", max_length=5000)
    voice_name: str = Field(default="Aoede", max_length=30)
    interview_topic: str = Field(default="", max_length=120)
    interview_topic_description: str = Field(default="", max_length=255)
    interview_mode: str = Field(default="topic", max_length=30)
    session_id: UUID | None = None
    reconnect: bool = False


class InterviewLiveConfig(BaseModel):
    api_version: str
    model: str
    ws_endpoint: str = ""
    input_sample_rate: int
    output_sample_rate: int
    max_reconnect_attempts: int
    auto_start_enabled: bool
    initial_client_turn_text: str
    input_audio_transcription_enabled: bool
    output_audio_transcription_enabled: bool
    client_audio_stream_end_ms: int = 700
    session_resumption: bool = True
    context_window_compression: bool = True


class InterviewTokenResponse(BaseModel):
    token: str
    expire_time: str
    model: str
    client_config: InterviewLiveConfig
    session_id: UUID
    user_name: str | None = None
    interview_topic: str
    interview_mode: str
    previous_questions_count: int
    required_technical_questions: int = 15
    reconnected: bool = False


class InterviewConfigResponse(BaseModel):
    config: InterviewLiveConfig


class InterviewTurnRequest(BaseModel):
    sequence: int = Field(ge=1)
    question: str = Field(min_length=1, max_length=4000)
    answer: str = Field(default="", max_length=8000)
    topic: str = Field(default="", max_length=120)
    asked_at: datetime | None = None
    answered_at: datetime | None = None


class InterviewFinishRequest(BaseModel):
    duration_seconds: int = Field(default=0, ge=0)
    completed_questions: int = Field(default=0, ge=0)


class InterviewTurnResponse(BaseModel):
    id: str
    session_id: str
    sequence: int
    question: str
    answer: str
    status: str
    matched: bool
    score: int
    marks_gained: float
    total_marks: int = 10
    feedback: str
    missing_keywords: list[str]
    strengths: list[str]
    asked_questions: int


class InterviewFinishResponse(BaseModel):
    session_id: str
    status: str
    review_status: str
    review_summary: str
    review_payload: dict
    duration_seconds: int
    completed_questions: int
    asked_questions: int
    correct_answers: int
    marks_gained: float
    total_marks: int
    average_score: int
    finished_at: datetime | None
    turns: list[dict]
