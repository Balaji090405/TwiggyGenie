"""Per-request authenticated context and DB session factory for MCP tools."""

from collections.abc import Callable, Generator
from contextlib import contextmanager
from contextvars import ContextVar

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.database import SessionLocal
from app.models import User

_current_user_id: ContextVar[int | None] = ContextVar(
    "twiggy_mcp_user_id",
    default=None,
)
_session_factory_override: Callable[[], Session] | None = None


def set_session_factory_override(factory: Callable[[], Session] | None) -> None:
    """Allow isolated test suites to inject a temporary database session factory."""
    global _session_factory_override
    _session_factory_override = factory


def get_session_factory() -> Callable[[], Session]:
    return _session_factory_override or SessionLocal


@contextmanager
def mcp_db_session() -> Generator[Session, None, None]:
    """Yield a scoped SQLAlchemy session for an MCP auth check or tool execution."""
    factory = get_session_factory()
    db = factory()
    try:
        yield db
    finally:
        db.close()


def bind_authenticated_user_id(user_id: int):
    """Bind the verified JWT user ID into the current async task context."""
    return _current_user_id.set(user_id)


def reset_authenticated_user_id(token) -> None:
    """Restore the previous context variable state."""
    _current_user_id.reset(token)


def get_authenticated_user_id() -> int:
    """Return the verified user ID for the current MCP request."""
    user_id = _current_user_id.get()
    if user_id is None:
        raise PermissionError("Authentication required for MCP tool execution.")
    return user_id


def load_authenticated_user(db: Session) -> User:
    """Load the verified authenticated User with profile from the active session."""
    user_id = get_authenticated_user_id()
    user = db.scalar(
        select(User).options(joinedload(User.profile)).where(User.id == user_id)
    )
    if user is None:
        raise PermissionError("Authenticated user no longer exists.")
    return user
