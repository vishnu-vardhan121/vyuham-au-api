from urllib.parse import urlencode

from fastapi import HTTPException, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.schemas.auth import AuthTokenResponse
from app.services.oauth import github as github_oauth
from app.services.oauth import google as google_oauth
from app.services.oauth.sync import sync_oauth_user


def oauth_error_redirect(error_code: str) -> RedirectResponse:
    settings = get_settings()
    return RedirectResponse(
        url=f"{settings.frontend_url.rstrip('/')}/login?error={error_code}"
    )


def oauth_success_redirect(auth: AuthTokenResponse) -> RedirectResponse:
    settings = get_settings()
    params = urlencode(
        {
            "access_token": auth.access_token,
            "refresh_token": auth.refresh_token,
            "expires_in": str(auth.expires_in),
        }
    )
    return RedirectResponse(
        url=f"{settings.frontend_url.rstrip('/')}/auth/callback?{params}"
    )


def start_google() -> RedirectResponse:
    if not google_oauth.google_is_configured():
        return oauth_error_redirect("google_not_configured")
    return RedirectResponse(url=google_oauth.build_google_authorize_url())


def handle_google_callback(
    db: Session,
    *,
    code: str | None,
    state: str | None,
    error: str | None,
) -> RedirectResponse:
    if error:
        return oauth_error_redirect("google_cancelled")
    if not code or not state:
        return oauth_error_redirect("google_failed")

    try:
        profile = google_oauth.fetch_google_profile(code, state)
        auth = sync_oauth_user(db, profile)
    except HTTPException:
        return oauth_error_redirect("google_failed")
    except Exception as exc:
        import logging

        logging.getLogger(__name__).exception("Google OAuth callback failed: %s", exc)
        return oauth_error_redirect("google_failed")

    return oauth_success_redirect(auth)


def start_github() -> RedirectResponse:
    if not github_oauth.github_is_configured():
        return oauth_error_redirect("github_not_configured")
    return RedirectResponse(url=github_oauth.build_github_authorize_url())


def handle_github_callback(
    db: Session,
    *,
    code: str | None,
    state: str | None,
    error: str | None,
    error_description: str | None,
) -> RedirectResponse:
    if error:
        return oauth_error_redirect("github_cancelled")
    if not code or not state:
        return oauth_error_redirect("github_failed")

    try:
        profile = github_oauth.fetch_github_profile(code, state)
        auth = sync_oauth_user(db, profile)
    except HTTPException:
        return oauth_error_redirect("github_failed")
    except Exception:
        return oauth_error_redirect("github_failed")

    return oauth_success_redirect(auth)
