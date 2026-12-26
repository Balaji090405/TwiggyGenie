"""Secure single-use password reset token service with anti-enumeration protection."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import logging
import secrets

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import PasswordResetToken, User, UserSecurityState
from app.security.password import hash_password
from app.services.email_service import EmailDeliveryError, send_password_reset_email

logger = logging.getLogger("twiggy.password_reset")

GENERIC_FORGOT_MESSAGE = (
    "If an account with that email exists, password reset instructions have been sent."
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def hash_reset_token(raw_token: str) -> str:
    """Compute SHA-256 hex digest of a raw password reset token."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _build_reset_url(raw_token: str) -> str:
    settings = get_settings()
    base = settings.allowed_origins[0].rstrip("/")
    return f"{base}/reset-password?token={raw_token}"


def request_password_reset(db: Session, *, email: str) -> str:
    """Create a hashed single-use reset token and attempt SMTP delivery.

    Security guarantees:
    - Always returns the exact same generic message (never reveals account existence).
    - Never logs or returns raw tokens.
    - Stores only SHA-256 token hash with 15-30 min TTL.
    - Marks any prior unused tokens for the user as used.
    """
    user = db.scalar(select(User).where(User.email == email))
    if user is None or user.is_eval_user:
        return GENERIC_FORGOT_MESSAGE

    settings = get_settings()
    ttl = settings.password_reset_ttl_minutes
    now = _utcnow()

    # Invalidate older active reset links for this account.
    db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=now)
        .execution_options(synchronize_session=False)
    )

    raw_token = secrets.token_urlsafe(32)
    token_row = PasswordResetToken(
        user_id=user.id,
        token_hash=hash_reset_token(raw_token),
        expires_at=now + timedelta(minutes=ttl),
        used_at=None,
        created_at=now,
    )
    db.add(token_row)
    db.commit()

    reset_url = _build_reset_url(raw_token)
    try:
        send_password_reset_email(
            to_email=user.email,
            recipient_name=user.name,
            reset_url=reset_url,
            expires_minutes=ttl,
        )
    except EmailDeliveryError:
        # Keep response generic to prevent user enumeration and never leak errors/tokens.
        logger.warning("Reset email delivery failed for user_id=%s.", user.id)

    return GENERIC_FORGOT_MESSAGE


def reset_password_with_token(
    db: Session,
    *,
    raw_token: str,
    new_password: str,
    confirm_password: str,
) -> str:
    """Validate and atomically consume a single-use reset token, updating password."""
    if new_password != confirm_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password and confirm password do not match.",
        )

    cleaned = raw_token.strip()
    token_hash = hash_reset_token(cleaned)
    now = _utcnow()

    record = db.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
    )
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid password reset link.",
        )
    if record.used_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This password reset link has already been used.",
        )
    if _ensure_utc(record.expires_at) <= now:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This password reset link has expired. Please request a new one.",
        )

    # Atomic single-use consumption prevents concurrent replay.
    res = db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.id == record.id,
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.expires_at > now,
        )
        .values(used_at=now)
        .execution_options(synchronize_session=False)
    )
    if res.rowcount != 1:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This password reset link has already been used or expired.",
        )

    user = db.get(User, record.user_id)
    if user is None:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Account no longer exists.",
        )

    user.hashed_password = hash_password(new_password)
    db.add(user)

    # Revoke all previously issued JWT sessions for this user (API + MCP).
    sec_state = db.get(UserSecurityState, user.id)
    if sec_state is None:
        sec_state = UserSecurityState(
            user_id=user.id,
            token_version=1,
            updated_at=now,
        )
        db.add(sec_state)
    else:
        sec_state.token_version = int(sec_state.token_version) + 1
        sec_state.updated_at = now
        db.add(sec_state)

    db.commit()
    return "Your password has been reset successfully. You can now log in."
