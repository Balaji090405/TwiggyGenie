"""Contextual recommendations API route (Bonus 4)."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.security.dependencies import get_current_user
from app.services.recommendation_service import build_contextual_recommendations

router = APIRouter(prefix="/api/recommendations", tags=["recommendations"])


@router.get("", summary="Get time-of-day, history, and optional-weather recommendations")
def read_recommendations(
    city: str | None = Query(default=None, max_length=100),
    hour: int | None = Query(default=None, ge=0, le=23),
    limit: int = Query(default=8, ge=1, le=20),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return build_contextual_recommendations(
        db,
        current_user,
        city=city,
        hour=hour,
        limit=limit,
    )
