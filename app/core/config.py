from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Vyuham-ai API"
    app_version: str = "0.1.0"
    api_prefix: str = "/api/v1"
    debug: bool = False

    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    database_url: str = "sqlite:///./vyuham_local.db"

    jwt_secret: str = ""
    jwt_algorithm: str = "HS256"
    jwt_access_expire_minutes: int = 60
    jwt_refresh_expire_days: int = 14

    frontend_url: str = "http://localhost:3000"

    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8001/api/v1/auth/google/callback"

    github_client_id: str = ""
    github_client_secret: str = ""
    github_redirect_uri: str = "http://localhost:8001/api/v1/auth/github/callback"

    gemini_api_key: str = ""
    gemini_live_api_version: str = "v1alpha"
    gemini_live_model_id: str = "gemini-2.5-flash-native-audio-preview-12-2025"
    gemini_live_default_voice: str = "Aoede"

    groq_api_key: str = ""
    groq_model: str = "llama-3.1-8b-instant"
    groq_turn_validation_timeout_seconds: float = 3.0
    groq_session_review_timeout_seconds: float = 6.0

    ai_interview_organization_name: str = "Vyuham-ai"
    ai_interview_location: str = "Hyderabad, India"
    ai_interview_duration_minutes: int = 30
    ai_interview_min_duration_minutes: int = 20
    ai_interview_min_questions: int = 15
    ai_interview_max_sentences_per_turn: int = 2
    ai_interview_resume_max_length: int = 3500
    ai_interview_temperature: float = 0.3
    ai_interview_token_uses: int = 5
    ai_interview_token_expire_minutes: int = 45
    ai_interview_new_session_expire_minutes: int = 10
    ai_interview_input_sample_rate: int = 16000
    ai_interview_output_sample_rate: int = 24000
    ai_interview_max_reconnect_attempts: int = 6
    ai_interview_auto_start_enabled: bool = False
    ai_interview_initial_client_turn_text: str = ""
    ai_interview_enable_input_audio_transcription: bool = True
    ai_interview_enable_output_audio_transcription: bool = True

    @property
    def cors_origin_list(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]


@lru_cache
def get_settings() -> Settings:
    return Settings()
