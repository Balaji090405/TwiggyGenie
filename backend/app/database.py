"""SQLAlchemy database engine, session factory, base model, and schema init."""

from collections.abc import Generator
import logging
from typing import Any

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

logger = logging.getLogger("twiggy.database")
settings = get_settings()


def _build_engine_kwargs(database_url: str) -> dict[str, Any]:
    """Build dialect-aware SQLAlchemy engine options for SQLite and Neon PostgreSQL."""
    kwargs: dict[str, Any] = {"pool_pre_ping": True}
    if database_url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False, "timeout": 30.0}
    else:
        # Serverless PostgreSQL (Neon) closes idle connections; recycle proactively and bound waits.
        kwargs["pool_recycle"] = 300
        kwargs["pool_timeout"] = 15
        kwargs["connect_args"] = {"connect_timeout": 10}
    return kwargs


engine = create_engine(
    settings.database_url,
    **_build_engine_kwargs(settings.database_url),
)


@event.listens_for(Engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection: Any, _connection_record: Any) -> None:
    """Ensure SQLite enforces foreign key constraints to match PostgreSQL behavior."""
    if dbapi_connection.__class__.__module__.startswith("sqlite3"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
    class_=Session,
)


class Base(DeclarativeBase):
    """Base declarative class shared by all ORM models (SQLite & PostgreSQL compatible)."""


def init_db(bind_engine: Engine | None = None) -> None:
    """Create all registered ORM tables if they do not exist yet."""
    import app.models  # noqa: F401  Ensure all models are registered on Base.metadata.

    Base.metadata.create_all(bind=bind_engine or engine)


def get_db() -> Generator[Session, None, None]:
    """Yield a scoped SQLAlchemy session for FastAPI request handlers."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database_connection() -> bool:
    """Verify database connectivity with a lightweight read-only query."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except Exception as exc:
        logger.warning("Database connectivity check failed: %s", type(exc).__name__)
        return False
