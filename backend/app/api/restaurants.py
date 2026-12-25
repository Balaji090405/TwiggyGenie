"""Restaurant discovery and menu API routes."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.schemas.restaurant import (
    RestaurantListResponse,
    RestaurantMenuResponse,
    RestaurantResponse,
)
from app.security.dependencies import get_optional_current_user
from app.services.restaurant_service import (
    get_restaurant_by_id,
    get_restaurant_menu,
    search_restaurants,
)

router = APIRouter(prefix="/api/restaurants", tags=["restaurants"])


@router.get(
    "",
    response_model=RestaurantListResponse,
    summary="Search restaurants with filters and distance-based ETA",
)
def list_restaurants(
    city: str | None = Query(default=None),
    cuisine: str | None = Query(default=None),
    is_veg: bool | None = Query(default=None),
    is_jain_friendly: bool | None = Query(default=None),
    min_rating: float | None = Query(default=None, ge=0, le=5),
    max_price: float | None = Query(default=None, ge=0),
    max_eta: int | None = Query(default=None, ge=0),
    open_only: bool = Query(default=False),
    lat: float | None = Query(default=None, ge=-90, le=90),
    lon: float | None = Query(default=None, ge=-180, le=180),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: User | None = Depends(get_optional_current_user),
) -> RestaurantListResponse:
    return search_restaurants(
        db,
        city=city,
        cuisine=cuisine,
        is_veg=is_veg,
        is_jain_friendly=is_jain_friendly,
        min_rating=min_rating,
        max_price=max_price,
        max_eta=max_eta,
        open_only=open_only,
        lat=lat,
        lon=lon,
        limit=limit,
        offset=offset,
        current_user=current_user,
    )


@router.get(
    "/{restaurant_id}",
    response_model=RestaurantResponse,
    summary="Get restaurant details and computed ETA",
)
def get_restaurant(
    restaurant_id: str,
    lat: float | None = Query(default=None, ge=-90, le=90),
    lon: float | None = Query(default=None, ge=-180, le=180),
    db: Session = Depends(get_db),
    current_user: User | None = Depends(get_optional_current_user),
) -> RestaurantResponse:
    return get_restaurant_by_id(
        db,
        restaurant_id,
        lat=lat,
        lon=lon,
        current_user=current_user,
    )


@router.get(
    "/{restaurant_id}/menu",
    response_model=RestaurantMenuResponse,
    summary="Get a restaurant's menu items",
)
def list_restaurant_menu(
    restaurant_id: str,
    is_veg: bool | None = Query(default=None),
    is_jain_friendly: bool | None = Query(default=None),
    max_price: float | None = Query(default=None, ge=0),
    available_only: bool = Query(default=True),
    search: str | None = Query(default=None),
    lat: float | None = Query(default=None, ge=-90, le=90),
    lon: float | None = Query(default=None, ge=-180, le=180),
    db: Session = Depends(get_db),
    current_user: User | None = Depends(get_optional_current_user),
) -> RestaurantMenuResponse:
    return get_restaurant_menu(
        db,
        restaurant_id,
        is_veg=is_veg,
        is_jain_friendly=is_jain_friendly,
        max_price=max_price,
        available_only=available_only,
        search=search,
        lat=lat,
        lon=lon,
        current_user=current_user,
    )
