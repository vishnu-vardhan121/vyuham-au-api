from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import HTTPException, status
from jwt.exceptions import InvalidTokenError

from app.core.security import _require_jwt_secret


@dataclass(frozen=True)
class OAuthProfile:
    provider: str
    provider_user_id: str
    email: str
    full_name: str | None
    avatar_url: str | None


def create_oauth_state(provider: str) -> str:
    expire = datetime.now(UTC) + timedelta(minutes=10)
    payload = {
        "provider": provider,
        "type": "oauth_state",
        "exp": expire,
    }
    return jwt.encode(payload, _require_jwt_secret(), algorithm="HS256")


def verify_oauth_state(state: str, provider: str) -> None:
    try:
        payload = jwt.decode(state, _require_jwt_secret(), algorithms=["HS256"])
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired OAuth state",
        ) from exc

    if payload.get("type") != "oauth_state" or payload.get("provider") != provider:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid OAuth state",
        )
