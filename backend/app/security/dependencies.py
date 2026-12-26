"""FastAPI authentication dependencies."""

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import User, UserSecurityState
from app.security.jwt_auth import decode_access_token

_bearer_scheme = HTTPBearer(auto_error=False)


def get_user_token_version(db: Session, user_id: int) -> int:
    """Return the user's current token version (0 when no security row exists yet)."""
    ver = db.scalar(
        select(UserSecurityState.token_version).where(
            UserSecurityState.user_id == user_id
        )
    )
    return int(ver) if ver is not None else 0


def _resolve_user_from_token(token: str, db: Session) -> User:
    payload = decode_access_token(token)
    raw_sub = payload.get("sub")
    try:
        user_id = int(str(raw_sub))
    except (TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token subject.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user = db.scalar(
        select(User).options(joinedload(User.profile)).where(User.id == user_id)
    )
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authenticated user no longer exists.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    raw_tv = payload.get("tv", 0)
    try:
        token_version = int(raw_tv)
    except (TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token version claim.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    current_version = get_user_token_version(db, user_id)
    if token_version < current_version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired after password change. Please log in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Require a valid Bearer JWT and return the corresponding User with profile."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return _resolve_user_from_token(credentials.credentials, db)


def get_optional_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    """Return authenticated User if a Bearer token is supplied; otherwise None."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        return None
    return _resolve_user_from_token(credentials.credentials, db)
