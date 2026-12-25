"""Health check API endpoint."""

from datetime import datetime, timezone

from fastapi import APIRouter
from pydantic import BaseModel

from app.config import get_settings
from app.database import check_database_connection

router = APIRouter(tags=["health"])


class DatabaseHealth(BaseModel):
    dialect: str
    status: str


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    environment: str
    database: DatabaseHealth
    timestamp: str


@router.get("/health", response_model=HealthResponse, summary="Service health check")
def get_health() -> HealthResponse:
    """Return service readiness and database connectivity status."""
    settings = get_settings()
    db_ok = check_database_connection()

    return HealthResponse(
        status="ok" if db_ok else "degraded",
        service="twiggy-api",
        version=settings.app_version,
        environment=settings.environment,
        database=DatabaseHealth(
            dialect=settings.database_dialect,
            status="connected" if db_ok else "unavailable",
        ),
        timestamp=datetime.now(timezone.utc).isoformat(),
    )
