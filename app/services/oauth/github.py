from urllib.parse import urlencode

import httpx
from fastapi import HTTPException, status

from app.core.config import get_settings
from app.services.oauth.types import OAuthProfile, create_oauth_state, verify_oauth_state

GITHUB_AUTH_URL = "https://github.com/login/oauth/authorize"
GITHUB_TOKEN_URL = "https://github.com/login/oauth/access_token"
GITHUB_USER_URL = "https://api.github.com/user"
GITHUB_EMAILS_URL = "https://api.github.com/user/emails"


def github_is_configured() -> bool:
    settings = get_settings()
    return bool(settings.github_client_id and settings.github_client_secret)


def build_github_authorize_url() -> str:
    settings = get_settings()
    params = {
        "client_id": settings.github_client_id,
        "redirect_uri": settings.github_redirect_uri,
        "scope": "read:user user:email",
        "state": create_oauth_state("github"),
    }
    return f"{GITHUB_AUTH_URL}?{urlencode(params)}"


def fetch_github_profile(code: str, state: str) -> OAuthProfile:
    verify_oauth_state(state, "github")
    settings = get_settings()

    token_response = httpx.post(
        GITHUB_TOKEN_URL,
        data={
            "code": code,
            "client_id": settings.github_client_id,
            "client_secret": settings.github_client_secret,
            "redirect_uri": settings.github_redirect_uri,
        },
        headers={"Accept": "application/json"},
        timeout=15.0,
    )
    if token_response.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to exchange GitHub authorization code",
        )

    access_token = token_response.json().get("access_token")
    if not access_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="GitHub did not return an access token",
        )

    auth_headers = {
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/vnd.github+json",
    }
    user_response = httpx.get(GITHUB_USER_URL, headers=auth_headers, timeout=15.0)
    if user_response.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to fetch GitHub profile",
        )

    user_data = user_response.json()
    provider_user_id = user_data.get("id")
    if not provider_user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="GitHub profile is missing user id",
        )

    email = user_data.get("email")
    if not email:
        emails_response = httpx.get(
            GITHUB_EMAILS_URL,
            headers=auth_headers,
            timeout=15.0,
        )
        if emails_response.status_code == 200:
            for entry in emails_response.json():
                if entry.get("primary") and entry.get("verified"):
                    email = entry.get("email")
                    break
            if not email:
                for entry in emails_response.json():
                    if entry.get("verified") and entry.get("email"):
                        email = entry.get("email")
                        break

    if not email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="GitHub account must expose a verified email",
        )

    return OAuthProfile(
        provider="github",
        provider_user_id=str(provider_user_id),
        email=email,
        full_name=user_data.get("name") or user_data.get("login"),
        avatar_url=user_data.get("avatar_url"),
    )
