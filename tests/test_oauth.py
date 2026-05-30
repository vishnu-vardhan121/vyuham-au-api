import os

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.oauth.sync import sync_oauth_user
from app.services.oauth.types import OAuthProfile

client = TestClient(app)


@pytest.fixture(autouse=True)
def configure_env(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-for-pytest-only")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./test_vyuham_oauth.db")
    monkeypatch.setenv("FRONTEND_URL", "http://localhost:3000")
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "")
    monkeypatch.setenv("GITHUB_CLIENT_ID", "")
    monkeypatch.setenv("GITHUB_CLIENT_SECRET", "")
    from app.core.config import get_settings

    get_settings.cache_clear()
    from app.db import session as db_session

    db_session._engine = None
    db_session._SessionLocal = None

    from app.db.base import Base
    from app.db.models.oauth_account import OAuthAccount  # noqa: F401
    from app.db.models.user import User  # noqa: F401
    from app.db.session import get_engine

    Base.metadata.create_all(bind=get_engine())
    yield
    Base.metadata.drop_all(bind=get_engine())
    if os.path.exists("test_vyuham_oauth.db"):
        os.remove("test_vyuham_oauth.db")
    get_settings.cache_clear()


def test_google_start_redirects_to_login_when_not_configured():
    response = client.get("/api/v1/auth/google/start", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "http://localhost:3000/login?error=google_not_configured"


def test_github_start_redirects_to_login_when_not_configured():
    response = client.get("/api/v1/auth/github/start", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "http://localhost:3000/login?error=github_not_configured"


def test_sync_oauth_user_creates_user_and_oauth_account():
    from app.db.session import get_session_factory

    db = get_session_factory()()
    try:
        auth = sync_oauth_user(
            db,
            OAuthProfile(
                provider="google",
                provider_user_id="google-123",
                email="oauth@example.com",
                full_name="OAuth User",
                avatar_url="https://example.com/avatar.png",
            ),
        )
    finally:
        db.close()

    assert auth.user.email == "oauth@example.com"
    assert auth.user.full_name == "OAuth User"
    assert auth.access_token
