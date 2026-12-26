"""JWT bearer token issuance and verification using PyJWT."""

from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from fastapi import HTTPException, status

from app.config import get_settings


def create_access_token(
    *,
    user_id: int,
    email: str,
    is_eval_user: bool = False,
    expires_minutes: int | None = None,
    token_version: int = 0,
) -> str:
    """Issue a signed JWT access token compatible with API and future MCP auth."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    ttl_minutes = (
        expires_minutes
        if expires_minutes is not None
        else (
            settings.eval_token_expire_minutes
            if is_eval_user
            else settings.jwt_expire_minutes
        )
    )
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "email": email,
        "is_eval": is_eval_user,
        "type": "access",
        "tv": int(token_version),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=ttl_minutes)).timestamp()),
    }
    return jwt.encode(
        payload,
        settings.effective_jwt_secret,
        algorithm=settings.jwt_algorithm,
    )


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT access token."""
    settings = get_settings()
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication token.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(
            token,
            settings.effective_jwt_secret,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "exp"]},
        )
    except jwt.PyJWTError as exc:
        raise credentials_error from exc

    if payload.get("type") != "access":
        raise credentials_error

    return payload
