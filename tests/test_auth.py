import os

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def configure_jwt_secret(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-for-pytest-only")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./test_vyuham_auth.db")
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
    if os.path.exists("test_vyuham_auth.db"):
        os.remove("test_vyuham_auth.db")
    get_settings.cache_clear()


def test_register_and_login():
    register = client.post(
        "/api/v1/auth/register",
        json={
            "email": "student@example.com",
            "password": "password123",
            "full_name": "Test User",
        },
    )
    assert register.status_code == 201
    data = register.json()
    assert data["token_type"] == "bearer"
    assert data["user"]["email"] == "student@example.com"
    assert "access_token" in data

    login = client.post(
        "/api/v1/auth/login",
        json={"email": "student@example.com", "password": "password123"},
    )
    assert login.status_code == 200
    assert login.json()["user"]["full_name"] == "Test User"

    me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {login.json()['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["email"] == "student@example.com"

    token = login.json()["access_token"]
    updated = client.patch(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "full_name": "Updated Name",
            "target_role": "Backend Developer",
            "english_level": "intermediate",
        },
    )
    assert updated.status_code == 200
    body = updated.json()
    assert body["full_name"] == "Updated Name"
    assert body["target_role"] == "Backend Developer"
    assert body["english_level"] == "intermediate"
