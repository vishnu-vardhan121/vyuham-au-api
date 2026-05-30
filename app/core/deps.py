from collections.abc import Generator
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import decode_access_token, extract_bearer_token
from app.db.models.user import User
from app.db.session import get_db_session


def get_settings_dep() -> Settings:
    return get_settings()


def get_db() -> Generator[Session, None, None]:
    yield from get_db_session()


def get_token_payload(
    authorization: Annotated[str | None, Header()] = None,
) -> dict:
    token = extract_bearer_token(authorization)
    return decode_access_token(token)


def get_current_user(
    db: Annotated[Session, Depends(get_db)],
    payload: Annotated[dict, Depends(get_token_payload)],
) -> User:
    user_id = UUID(str(payload["sub"]))
    user = db.get(User, user_id)
    if not user:
        from fastapi import HTTPException, status

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    if not user.is_active:
        from fastapi import HTTPException, status

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive",
        )
    return user


SettingsDep = Annotated[Settings, Depends(get_settings_dep)]
DbDep = Annotated[Session, Depends(get_db)]
TokenPayloadDep = Annotated[dict, Depends(get_token_payload)]
CurrentUserDep = Annotated[User, Depends(get_current_user)]
