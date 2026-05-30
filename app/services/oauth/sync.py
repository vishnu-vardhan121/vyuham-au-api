from sqlalchemy import select
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.db.models.oauth_account import OAuthAccount
from app.db.models.user import User
from app.schemas.auth import AuthTokenResponse
from app.services.auth_service import build_auth_response
from app.services.oauth.types import OAuthProfile


def sync_oauth_user(db: Session, profile: OAuthProfile) -> AuthTokenResponse:
    email = profile.email.strip().lower()

    oauth_account = db.scalar(
        select(OAuthAccount).where(
            OAuthAccount.provider == profile.provider,
            OAuthAccount.provider_user_id == profile.provider_user_id,
        )
    )
    if oauth_account:
        user = db.get(User, oauth_account.user_id)
        if not user or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User account is inactive",
            )
        _update_user_profile(user, profile)
        db.commit()
        db.refresh(user)
        return build_auth_response(user)

    user = db.scalar(select(User).where(User.email == email))
    if user:
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User account is inactive",
            )
        _update_user_profile(user, profile)
        db.add(
            OAuthAccount(
                user_id=user.id,
                provider=profile.provider,
                provider_user_id=profile.provider_user_id,
                provider_email=email,
            )
        )
        db.commit()
        db.refresh(user)
        return build_auth_response(user)

    user = User(
        email=email,
        full_name=profile.full_name,
        avatar_url=profile.avatar_url,
        password_hash=None,
    )
    db.add(user)
    db.flush()
    db.add(
        OAuthAccount(
            user_id=user.id,
            provider=profile.provider,
            provider_user_id=profile.provider_user_id,
            provider_email=email,
        )
    )
    db.commit()
    db.refresh(user)
    return build_auth_response(user)


def _update_user_profile(user: User, profile: OAuthProfile) -> None:
    if profile.full_name and not user.full_name:
        user.full_name = profile.full_name
    if profile.avatar_url:
        user.avatar_url = profile.avatar_url
