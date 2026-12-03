"""Authentication API routes."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import rate_limit
from app.core.security import (
    CSRF_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    SESSION_TTL_SECONDS,
    SessionStore,
    get_session_store,
)
from app.models.identity import Organization, User
from app.modules.audit.service import record_audit_event
from app.modules.auth.deps import ActorContext, get_current_actor
from app.modules.auth.schemas import (
    AuthMessageOut,
    AuthUserOut,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    ProfileUpdateRequest,
    ResetPasswordRequest,
    SignupRequest,
)
from app.modules.auth.service import (
    authenticate_user,
    change_user_password,
    request_password_reset,
    reset_password_with_token,
    signup_user_and_org,
)

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def _set_auth_cookies(response: Response, session_token: str, csrf_token: str) -> None:
    is_secure = get_settings().app_env != "local"
    same_site: Literal["lax", "strict", "none"] = "none" if is_secure else "lax"
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=session_token,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        secure=is_secure,
        samesite=same_site,
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        max_age=SESSION_TTL_SECONDS,
        httponly=False,
        secure=is_secure,
        samesite=same_site,
        path="/",
    )


@router.post(
    "/signup",
    response_model=AuthUserOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit(scope="auth_signup", limit=10, window_seconds=60))],
)
def signup(
    payload: SignupRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    session_store: SessionStore = Depends(get_session_store),
) -> AuthUserOut:
    """Register a new user and organization."""
    user, org, membership = signup_user_and_org(db, payload, request=request)
    token, session_data = session_store.create(user.id, org.id)
    _set_auth_cookies(response, token, session_data.csrf_token)
    return AuthUserOut(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        organization_id=org.id,
        organization_name=org.name,
        role=membership.role,
        csrf_token=session_data.csrf_token,
    )


@router.post(
    "/login",
    response_model=AuthUserOut,
    dependencies=[Depends(rate_limit(scope="auth_login", limit=20, window_seconds=60))],
)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    session_store: SessionStore = Depends(get_session_store),
) -> AuthUserOut:
    """Sign in with email and password."""
    user, org, membership = authenticate_user(db, payload, request=request)
    token, session_data = session_store.create(user.id, org.id)
    _set_auth_cookies(response, token, session_data.csrf_token)
    return AuthUserOut(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        organization_id=org.id,
        organization_name=org.name,
        role=membership.role,
        csrf_token=session_data.csrf_token,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    actor: ActorContext = Depends(get_current_actor),
    db: Session = Depends(get_db),
    session_store: SessionStore = Depends(get_session_store),
) -> None:
    """Invalidate current session and clear cookies."""
    session_token = request.cookies.get(SESSION_COOKIE_NAME)
    if session_token:
        session_store.delete(session_token)
    record_audit_event(
        db,
        event_type="auth.logout",
        organization_id=actor.organization_id,
        actor_user_id=actor.user_id,
        request=request,
    )
    db.commit()
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    response.delete_cookie(CSRF_COOKIE_NAME, path="/")


@router.get("/me", response_model=AuthUserOut)
def me(
    actor: ActorContext = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> AuthUserOut:
    """Return current authenticated user and organization."""
    if actor.user_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="API key callers do not have a user profile",
        )
    user = db.get(User, actor.user_id)
    org = db.get(Organization, actor.organization_id)
    if user is None or org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    return AuthUserOut(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        organization_id=org.id,
        organization_name=org.name,
        role=actor.role,
        csrf_token=actor.csrf_token or "",
    )


@router.patch("/me", response_model=AuthUserOut)
def update_me(
    payload: ProfileUpdateRequest,
    request: Request,
    actor: ActorContext = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> AuthUserOut:
    """Update authenticated user's profile (full name)."""
    if actor.user_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="API key callers do not have a user profile",
        )
    user = db.get(User, actor.user_id)
    org = db.get(Organization, actor.organization_id)
    if user is None or org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")

    user.full_name = payload.full_name.strip()
    record_audit_event(
        db,
        event_type="auth.profile_updated",
        organization_id=org.id,
        actor_user_id=user.id,
        resource_type="user",
        resource_id=user.id,
        request=request,
    )
    db.commit()
    return AuthUserOut(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        organization_id=org.id,
        organization_name=org.name,
        role=actor.role,
        csrf_token=actor.csrf_token or "",
    )


@router.post(
    "/change-password",
    response_model=AuthMessageOut,
    dependencies=[Depends(rate_limit(scope="auth_change_password", limit=10, window_seconds=60))],
)
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    actor: ActorContext = Depends(get_current_actor),
    db: Session = Depends(get_db),
    session_store: SessionStore = Depends(get_session_store),
) -> AuthMessageOut:
    """Change password for the currently signed-in user."""
    if actor.user_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="API key callers do not have a user password",
        )
    user = db.get(User, actor.user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")

    change_user_password(
        db,
        user,
        organization_id=actor.organization_id,
        current_password=payload.current_password,
        new_password=payload.new_password,
        request=request,
        session_store=session_store,
    )
    return AuthMessageOut(message="Password updated successfully.")


@router.post(
    "/forgot-password",
    response_model=AuthMessageOut,
    dependencies=[Depends(rate_limit(scope="auth_forgot_password", limit=5, window_seconds=60))],
)
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> AuthMessageOut:
    """Request a password reset link by email."""
    dev_url = request_password_reset(db, payload.email, request=request)
    return AuthMessageOut(
        message="If an account with that email exists, a password reset link has been sent.",
        dev_reset_url=dev_url,
    )


@router.post(
    "/reset-password",
    response_model=AuthMessageOut,
    dependencies=[Depends(rate_limit(scope="auth_reset_password", limit=10, window_seconds=60))],
)
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
    session_store: SessionStore = Depends(get_session_store),
) -> AuthMessageOut:
    """Reset password using a one-time reset token."""
    reset_password_with_token(
        db,
        token=payload.token,
        new_password=payload.new_password,
        request=request,
        session_store=session_store,
    )
    return AuthMessageOut(message="Your password has been reset. You can now sign in.")
