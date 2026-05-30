from fastapi import APIRouter, Query
from fastapi.responses import RedirectResponse

from app.core.deps import CurrentUserDep, DbDep
from app.schemas.auth import (
    AuthTokenResponse,
    LoginRequest,
    RegisterRequest,
    UpdateProfileRequest,
    UserResponse,
)
from app.services import auth_service
from app.services.oauth.flow import (
    handle_github_callback,
    handle_google_callback,
    start_github,
    start_google,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=AuthTokenResponse, status_code=201)
def register(body: RegisterRequest, db: DbDep):
    return auth_service.register_user(
        db,
        email=body.email,
        password=body.password,
        full_name=body.full_name,
    )


@router.post("/login", response_model=AuthTokenResponse)
def login(body: LoginRequest, db: DbDep):
    return auth_service.login_user(
        db,
        email=body.email,
        password=body.password,
    )


@router.get("/me", response_model=UserResponse)
def get_me(current_user: CurrentUserDep):
    return UserResponse.model_validate(current_user)


@router.patch("/me", response_model=UserResponse)
def update_me(
    body: UpdateProfileRequest,
    db: DbDep,
    current_user: CurrentUserDep,
):
    if body.full_name is not None:
        current_user.full_name = body.full_name
    if body.target_role is not None:
        current_user.target_role = body.target_role
    if body.english_level is not None:
        current_user.english_level = body.english_level

    db.add(current_user)
    db.commit()
    db.refresh(current_user)
    return UserResponse.model_validate(current_user)


@router.get("/google/start")
def google_start() -> RedirectResponse:
    return start_google()


@router.get("/google/callback")
def google_callback(
    db: DbDep,
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
) -> RedirectResponse:
    return handle_google_callback(db, code=code, state=state, error=error)


@router.get("/github/start")
def github_start() -> RedirectResponse:
    return start_github()


@router.get("/github/callback")
def github_callback(
    db: DbDep,
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    error_description: str | None = Query(default=None),
) -> RedirectResponse:
    return handle_github_callback(
        db,
        code=code,
        state=state,
        error=error,
        error_description=error_description,
    )
