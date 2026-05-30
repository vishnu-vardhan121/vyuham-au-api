import os
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def configure_env(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-for-pytest-only")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./test_vyuham_interview.db")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "")
    monkeypatch.setenv("GITHUB_CLIENT_ID", "")
    monkeypatch.setenv("GITHUB_CLIENT_SECRET", "")
    from app.core.config import get_settings

    get_settings.cache_clear()
    from app.db import session as db_session

    db_session._engine = None
    db_session._SessionLocal = None
    db_session._engine_url = None

    from app.db.base import Base
    from app.db.models.interview_session import InterviewSession  # noqa: F401
    from app.db.models.interview_turn import InterviewTurn  # noqa: F401
    from app.db.models.oauth_account import OAuthAccount  # noqa: F401
    from app.db.models.user import User  # noqa: F401
    from app.db.session import get_engine

    Base.metadata.create_all(bind=get_engine())
    yield
    Base.metadata.drop_all(bind=get_engine())
    if os.path.exists("test_vyuham_interview.db"):
        os.remove("test_vyuham_interview.db")
    get_settings.cache_clear()


def _register_and_get_token():
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": "interview@example.com",
            "password": "password123",
            "full_name": "Interview User",
        },
    )
    assert response.status_code == 201
    return response.json()["access_token"]


def test_interview_config_is_public():
    response = client.get("/api/v1/interview/config")
    assert response.status_code == 200
    body = response.json()
    assert body["config"]["model"]
    assert body["config"]["input_sample_rate"] == 16000


def test_interview_token_requires_auth():
    response = client.post(
        "/api/v1/interview/token",
        json={"interview_topic": "JavaScript"},
    )
    assert response.status_code == 401


def test_interview_token_requires_topic_for_new_session():
    token = _register_and_get_token()
    response = client.post(
        "/api/v1/interview/token",
        headers={"Authorization": f"Bearer {token}"},
        json={},
    )
    assert response.status_code == 400


def test_turn_save_and_finish_without_groq(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    get_settings.cache_clear()

    token = _register_and_get_token()
    headers = {"Authorization": f"Bearer {token}"}

    with patch(
        "app.routers.interview.create_constrained_token",
        return_value={
            "token": "fake",
            "expire_time": "2099-01-01T00:00:00Z",
            "model": "test-model",
            "client_config": {
                "api_version": "v1alpha",
                "model": "test-model",
                "ws_endpoint": (
                    "wss://generativelanguage.googleapis.com/ws/"
                    "google.ai.generativelanguage.v1alpha.GenerativeService"
                    ".BidiGenerateContentConstrained"
                ),
                "input_sample_rate": 16000,
                "output_sample_rate": 24000,
                "max_reconnect_attempts": 6,
                "auto_start_enabled": True,
                "initial_client_turn_text": "",
                "input_audio_transcription_enabled": True,
                "output_audio_transcription_enabled": True,
                "client_audio_stream_end_ms": 700,
            },
        },
    ):
        token_response = client.post(
            "/api/v1/interview/token",
            headers=headers,
            json={"interview_topic": "React Developer", "interview_mode": "topic"},
        )
    assert token_response.status_code == 200
    session_id = token_response.json()["session_id"]

    turn_response = client.post(
        f"/api/v1/interview/sessions/{session_id}/turns",
        headers=headers,
        json={
            "sequence": 1,
            "question": "What is React?",
            "answer": "React is a JavaScript library for building user interfaces with components.",
            "topic": "React Developer",
        },
    )
    assert turn_response.status_code == 200
    assert turn_response.json()["sequence"] == 1

    finish_response = client.post(
        f"/api/v1/interview/sessions/{session_id}/finish",
        headers=headers,
        json={"duration_seconds": 120},
    )
    assert finish_response.status_code == 200
    body = finish_response.json()
    assert body["status"] == "completed"
    assert len(body["turns"]) >= 1

    list_response = client.get("/api/v1/interview/sessions", headers=headers)
    assert list_response.status_code == 200
    assert list_response.json()["history"]["total_available"] >= 1

    detail_response = client.get(
        f"/api/v1/interview/sessions/{session_id}",
        headers=headers,
    )
    assert detail_response.status_code == 200
    assert detail_response.json()["turns"]


def test_list_hides_empty_started_sessions():
    token = _register_and_get_token()
    headers = {"Authorization": f"Bearer {token}"}

    with patch(
        "app.routers.interview.create_constrained_token",
        return_value={
            "token": "fake",
            "expire_time": "2099-01-01T00:00:00Z",
            "model": "test-model",
            "client_config": {
                "api_version": "v1alpha",
                "model": "test-model",
                "ws_endpoint": (
                    "wss://generativelanguage.googleapis.com/ws/"
                    "google.ai.generativelanguage.v1alpha.GenerativeService"
                    ".BidiGenerateContentConstrained"
                ),
                "input_sample_rate": 16000,
                "output_sample_rate": 24000,
                "max_reconnect_attempts": 6,
                "auto_start_enabled": True,
                "initial_client_turn_text": "",
                "input_audio_transcription_enabled": True,
                "output_audio_transcription_enabled": True,
                "client_audio_stream_end_ms": 700,
            },
        },
    ):
        for _ in range(3):
            client.post(
                "/api/v1/interview/token",
                headers=headers,
                json={"interview_topic": "Ghost Topic", "interview_mode": "topic"},
            )

    listed = client.get("/api/v1/interview/sessions", headers=headers)
    assert listed.status_code == 200
    assert listed.json()["history"]["total_available"] == 0


def test_interview_token_without_gemini_key_returns_503():
    token = _register_and_get_token()
    response = client.post(
        "/api/v1/interview/token",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "interview_topic": "JavaScript",
            "interview_topic_description": "Frontend fundamentals",
            "interview_mode": "topic",
        },
    )
    assert response.status_code == 503
    assert "GEMINI_API_KEY" in response.json()["detail"]
