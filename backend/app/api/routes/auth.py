"""Authentication & secure first-run administrator setup routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.models.entities import AdminUser
from app.security.auth import (
    create_session,
    destroy_session,
    get_current_admin,
    get_current_session,
    hash_password,
    rate_limiter,
    validate_password_strength,
    verify_password,
)
from app.security.secrets import constant_time_equals
from app.services.audit import log_audit

router = APIRouter(prefix="/api/auth", tags=["auth"])


class SetupRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(default="Owner", min_length=1, max_length=120)
    password: str = Field(min_length=10, max_length=128)
    setup_token: str | None = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserResponse(BaseModel):
    id: str
    email: str
    full_name: str
    last_login_at: str | None


@router.get("/status")
def auth_status(request: Request, db: Session = Depends(get_db)) -> dict:
    """Return whether initial admin setup is required and whether current cookie is valid."""
    settings = get_settings()
    admin_count = db.execute(select(func.count(AdminUser.id))).scalar_one()
    setup_required = admin_count == 0
    requires_token = bool(settings.first_run_setup_token.strip())

    authenticated = False
    user_info = None
    try:
        sess = get_current_session(request, db)
        user = db.get(AdminUser, sess.user_id)
        if user and user.is_active:
            authenticated = True
            user_info = {
                "id": user.id,
                "email": user.email,
                "full_name": user.full_name,
                "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
            }
    except HTTPException:
        pass

    return {
        "setup_required": setup_required,
        "setup_requires_token": requires_token,
        "authenticated": authenticated,
        "user": user_info,
        "app_name": settings.app_name,
    }


@router.post("/setup", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def first_run_setup(
    body: SetupRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> UserResponse:
    """Create the single owner administrator account on first run. No public registration allowed."""
    client_ip = request.client.host if request.client else "unknown"
    rate_limiter.check(f"setup:{client_ip}", max_requests=10, window_seconds=300)

    admin_count = db.execute(select(func.count(AdminUser.id))).scalar_one()
    if admin_count > 0:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator account already exists. Public registration is disabled.",
        )

    settings = get_settings()
    if settings.first_run_setup_token.strip():
        if not constant_time_equals(body.setup_token, settings.first_run_setup_token.strip()):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid first-run setup token.",
            )

    validate_password_strength(body.password)

    user = AdminUser(
        email=body.email.lower().strip(),
        full_name=body.full_name.strip(),
        password_hash=hash_password(body.password),
        is_active=True,
    )
    db.add(user)
    db.flush()
    log_audit(
        db,
        category="security",
        action="admin_initialized",
        actor=user.email,
        entity_type="admin_user",
        entity_id=user.id,
        message="Initial administrator account created via first-run setup.",
    )
    db.commit()
    db.refresh(user)

    create_session(
        db,
        user,
        response,
        user_agent=request.headers.get("user-agent"),
        ip_address=client_ip,
    )
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        last_login_at=user.last_login_at.isoformat() if user.last_login_at else None,
    )


@router.post("/login", response_model=UserResponse)
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> UserResponse:
    client_ip = request.client.host if request.client else "unknown"
    rate_limiter.check(f"login:{client_ip}", max_requests=15, window_seconds=300)

    email = body.email.lower().strip()
    user = db.execute(select(AdminUser).where(AdminUser.email == email)).scalar_one_or_none()
    if not user or not user.is_active or not verify_password(user.password_hash, body.password):
        log_audit(
            db,
            category="security",
            level="warning",
            action="login_failed",
            actor=email,
            message="Failed login attempt.",
            commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    create_session(
        db,
        user,
        response,
        user_agent=request.headers.get("user-agent"),
        ip_address=client_ip,
    )
    log_audit(
        db,
        category="security",
        action="login_success",
        actor=user.email,
        entity_type="admin_user",
        entity_id=user.id,
        message="Administrator logged in.",
        commit=True,
    )
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        last_login_at=user.last_login_at.isoformat() if user.last_login_at else None,
    )


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict:
    destroy_session(db, request, response)
    return {"ok": True}


@router.get("/me", response_model=UserResponse)
def get_me(user: AdminUser = Depends(get_current_admin)) -> UserResponse:
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        last_login_at=user.last_login_at.isoformat() if user.last_login_at else None,
    )
