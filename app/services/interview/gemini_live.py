"""Gemini Live ephemeral token generation."""

from datetime import UTC, datetime, timedelta

from app.core.config import get_settings
from app.services.interview.prompts import build_system_instruction

DEFAULT_VOICE = "Aoede"
ALLOWED_VOICE_NAMES = frozenset(["Aoede", "Puck", "Kore", "Charon", "Fenrir"])


def _settings():
    return get_settings()


def _get_api_key() -> str:
    key = _settings().gemini_api_key.strip()
    if not key:
        raise ValueError(
            "GEMINI_API_KEY is not configured. Add it to .env for AI interviews."
        )
    return key


def _get_genai_client(api_key: str | None = None):
    from google import genai

    settings = _settings()
    return genai.Client(
        api_key=api_key or _get_api_key(),
        http_options={"api_version": settings.gemini_live_api_version},
    )


def _error_message(error: Exception) -> str:
    error_msg = (
        getattr(error, "message", None)
        or getattr(error, "details", None)
        or str(error)
        or repr(error)
    )
    if isinstance(error_msg, bytes):
        error_msg = error_msg.decode("utf-8", errors="replace")
    return str(error_msg)


def _is_native_audio_model(model_id: str | None = None) -> bool:
    settings = _settings()
    model = model_id or settings.gemini_live_model_id
    return "native-audio" in str(model).lower()


def _ws_endpoint(api_version: str) -> str:
    base = (
        "wss://generativelanguage.googleapis.com/ws/"
        f"google.ai.generativelanguage.{api_version}.GenerativeService"
    )
    return f"{base}.BidiGenerateContentConstrained"


def get_live_config() -> dict:
    settings = _settings()
    api_version = settings.gemini_live_api_version
    return {
        "api_version": api_version,
        "model": settings.gemini_live_model_id,
        "ws_endpoint": _ws_endpoint(api_version),
        "input_sample_rate": settings.ai_interview_input_sample_rate,
        "output_sample_rate": settings.ai_interview_output_sample_rate,
        "max_reconnect_attempts": settings.ai_interview_max_reconnect_attempts,
        "auto_start_enabled": settings.ai_interview_auto_start_enabled,
        "initial_client_turn_text": settings.ai_interview_initial_client_turn_text,
        "input_audio_transcription_enabled": (
            settings.ai_interview_enable_input_audio_transcription
        ),
        "output_audio_transcription_enabled": (
            settings.ai_interview_enable_output_audio_transcription
        ),
        # HirecruitAI: WebSocket constrained endpoint + 700 ms client silence end.
        "client_audio_stream_end_ms": 700,
        "session_resumption": True,
        "context_window_compression": True,
    }


def create_constrained_token(
    *,
    resume_text: str = "",
    voice_name: str = DEFAULT_VOICE,
    interview_topic: str = "",
    interview_topic_description: str = "",
    interview_mode: str = "",
    previous_questions: list[str] | None = None,
) -> dict:
    settings = _settings()
    if voice_name not in ALLOWED_VOICE_NAMES:
        voice_name = settings.gemini_live_default_voice or DEFAULT_VOICE

    system_instruction = build_system_instruction(
        resume_text=resume_text,
        interview_topic=interview_topic,
        interview_topic_description=interview_topic_description,
        interview_mode=interview_mode,
        previous_questions=previous_questions,
    )

    now = datetime.now(UTC)
    expire_time = now + timedelta(minutes=settings.ai_interview_token_expire_minutes)
    new_session_expire_time = now + timedelta(
        minutes=settings.ai_interview_new_session_expire_minutes
    )

    # Align with HirecruitAI constrained token: resumption + compression, no
    # disabled server VAD. Omit realtimeInputConfig so Gemini uses default VAD.
    live_config = {
        "responseModalities": ["AUDIO"],
        "temperature": settings.ai_interview_temperature,
        "sessionResumption": {},
        "contextWindowCompression": {
            "slidingWindow": {"targetTokens": 6000},
        },
        "speechConfig": {
            "voiceConfig": {
                "prebuiltVoiceConfig": {"voiceName": voice_name},
            },
        },
        "systemInstruction": {
            "parts": [{"text": system_instruction}],
        },
    }

    if settings.ai_interview_enable_input_audio_transcription:
        live_config["input_audio_transcription"] = {}

    if settings.ai_interview_enable_output_audio_transcription:
        live_config["output_audio_transcription"] = {}

    config = {
        "uses": settings.ai_interview_token_uses,
        "expire_time": expire_time,
        "new_session_expire_time": new_session_expire_time,
        "live_connect_constraints": {
            "model": settings.gemini_live_model_id,
            "config": live_config,
        },
        "http_options": {"api_version": settings.gemini_live_api_version},
    }

    client = _get_genai_client()
    token = client.auth_tokens.create(config=config)

    return {
        "token": token.name,
        "expire_time": expire_time.isoformat(),
        "model": settings.gemini_live_model_id,
        "client_config": get_live_config(),
    }
