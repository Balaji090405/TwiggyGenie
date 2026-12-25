"""Restaurant catalog search and menu retrieval services."""

from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Dish, Restaurant, User


def resolve_restaurant(db: Session, restaurant_id: int | str) -> Restaurant | None:
    """Resolve a restaurant by integer primary key or external_id (e.g. 'R001')."""
    if isinstance(restaurant_id, int):
        return db.get(Restaurant, restaurant_id)
    cleaned = str(restaurant_id).strip()
    if not cleaned:
        return None
    if cleaned.isdigit():
        return db.get(Restaurant, int(cleaned))
    return db.scalar(
        select(Restaurant).where(func.upper(Restaurant.external_id) == cleaned.upper())
    )
from app.schemas.restaurant import (
    DishResponse,
    ETAResponse,
    RestaurantListResponse,
    RestaurantMenuResponse,
    RestaurantResponse,
)
from app.security.policy import sanitize_untrusted_text
from app.services.eta_service import calculate_eta


def _profile_coords(user: User | None) -> tuple[float | None, float | None, str | None]:
    if user is None or user.profile is None:
        return None, None, None
    return user.profile.latitude, user.profile.longitude, user.profile.city or None


def _build_restaurant_response(
    restaurant: Restaurant,
    *,
    request_lat: float | None = None,
    request_lon: float | None = None,
    city: str | None = None,
    current_user: User | None = None,
    prep_time_override: int | None = None,
    min_dish_price: float | None = None,
    matching_dishes_count: int | None = None,
) -> RestaurantResponse:
    prof_lat, prof_lon, prof_city = _profile_coords(current_user)
    prep_minutes = (
        prep_time_override
        if prep_time_override is not None
        else restaurant.average_prep_time
    )
    eta = calculate_eta(
        prep_time_minutes=prep_minutes,
        restaurant_lat=restaurant.latitude,
        restaurant_lon=restaurant.longitude,
        request_lat=request_lat,
        request_lon=request_lon,
        profile_lat=prof_lat,
        profile_lon=prof_lon,
        city=city or prof_city,
        restaurant_city=restaurant.city,
    )
    return RestaurantResponse(
        id=restaurant.id,
        external_id=restaurant.external_id,
        name=sanitize_untrusted_text(restaurant.name),
        description=sanitize_untrusted_text(restaurant.description),
        cuisine=sanitize_untrusted_text(restaurant.cuisine),
        city=sanitize_untrusted_text(restaurant.city),
        latitude=restaurant.latitude,
        longitude=restaurant.longitude,
        rating=restaurant.rating,
        is_open=restaurant.is_open,
        opening_hours=sanitize_untrusted_text(restaurant.opening_hours),
        average_prep_time=restaurant.average_prep_time,
        eta=ETAResponse(
            prep_time_minutes=eta.prep_time_minutes,
            distance_km=eta.distance_km,
            travel_time_minutes=eta.travel_time_minutes,
            eta_minutes=eta.eta_minutes,
            eta_source=eta.eta_source,
        ),
        min_dish_price=min_dish_price,
        matching_dishes_count=matching_dishes_count,
    )


def _build_dish_response(dish: Dish) -> DishResponse:
    return DishResponse(
        id=dish.id,
        external_id=dish.external_id,
        restaurant_id=dish.restaurant_id,
        name=sanitize_untrusted_text(dish.name),
        description=sanitize_untrusted_text(dish.description),
        price=float(dish.price),
        is_veg=dish.is_veg,
        contains_egg=dish.contains_egg,
        is_jain_friendly=dish.is_jain_friendly,
        spice_level=sanitize_untrusted_text(dish.spice_level),
        allergens=list(dish.allergens or []),
        prep_time=dish.prep_time,
        rating=dish.rating,
        availability=dish.availability,
    )


def search_restaurants(
    db: Session,
    *,
    city: str | None = None,
    cuisine: str | None = None,
    is_veg: bool | None = None,
    is_jain_friendly: bool | None = None,
    min_rating: float | None = None,
    max_price: float | None = None,
    max_eta: int | None = None,
    open_only: bool = False,
    lat: float | None = None,
    lon: float | None = None,
    limit: int = 50,
    offset: int = 0,
    current_user: User | None = None,
) -> RestaurantListResponse:
    """Query restaurants with optional catalog, dish, rating, price, open, and ETA filters."""
    query = select(Restaurant)

    if city:
        query = query.where(func.lower(Restaurant.city) == city.strip().lower())
    if cuisine:
        query = query.where(
            func.lower(Restaurant.cuisine).like(f"%{cuisine.strip().lower()}%")
        )
    if min_rating is not None:
        query = query.where(Restaurant.rating >= min_rating)
    if open_only:
        query = query.where(Restaurant.is_open.is_(True))

    dish_filters_active = (
        is_veg is not None or is_jain_friendly is not None or max_price is not None
    )

    if dish_filters_active:
        dish_sub = select(
            Dish.restaurant_id,
            func.min(Dish.price).label("min_price"),
            func.count(Dish.id).label("match_count"),
            func.min(Dish.prep_time).label("min_prep"),
        ).where(Dish.availability.is_(True))

        if is_veg is True:
            dish_sub = dish_sub.where(Dish.is_veg.is_(True))
        elif is_veg is False:
            dish_sub = dish_sub.where(Dish.is_veg.is_(False))

        if is_jain_friendly is True:
            dish_sub = dish_sub.where(
                Dish.is_jain_friendly.is_(True), Dish.is_veg.is_(True)
            )
        if max_price is not None:
            dish_sub = dish_sub.where(Dish.price <= Decimal(str(max_price)))

        dish_sub = dish_sub.group_by(Dish.restaurant_id).subquery()
        query = select(
            Restaurant,
            dish_sub.c.min_price,
            dish_sub.c.match_count,
            dish_sub.c.min_prep,
        ).join(dish_sub, Restaurant.id == dish_sub.c.restaurant_id)

        if city:
            query = query.where(func.lower(Restaurant.city) == city.strip().lower())
        if cuisine:
            query = query.where(
                func.lower(Restaurant.cuisine).like(f"%{cuisine.strip().lower()}%")
            )
        if min_rating is not None:
            query = query.where(Restaurant.rating >= min_rating)
        if open_only:
            query = query.where(Restaurant.is_open.is_(True))

        rows = db.execute(
            query.order_by(Restaurant.rating.desc(), Restaurant.id.asc())
        ).all()
        candidates = [
            _build_restaurant_response(
                restaurant,
                request_lat=lat,
                request_lon=lon,
                city=city,
                current_user=current_user,
                prep_time_override=int(min_prep) if min_prep is not None else None,
                min_dish_price=float(min_price) if min_price is not None else None,
                matching_dishes_count=int(match_count) if match_count is not None else 0,
            )
            for restaurant, min_price, match_count, min_prep in rows
        ]
    else:
        restaurants = db.scalars(
            query.order_by(Restaurant.rating.desc(), Restaurant.id.asc())
        ).all()

        # Enrich with lowest available dish price per restaurant in a single query.
        stats_rows = db.execute(
            select(
                Dish.restaurant_id,
                func.min(Dish.price),
                func.count(Dish.id),
            )
            .where(Dish.availability.is_(True))
            .group_by(Dish.restaurant_id)
        ).all()
        stats_map = {
            rid: (float(min_p) if min_p is not None else None, int(cnt))
            for rid, min_p, cnt in stats_rows
        }

        candidates = [
            _build_restaurant_response(
                restaurant,
                request_lat=lat,
                request_lon=lon,
                city=city,
                current_user=current_user,
                min_dish_price=stats_map.get(restaurant.id, (None, 0))[0],
                matching_dishes_count=stats_map.get(restaurant.id, (None, 0))[1],
            )
            for restaurant in restaurants
        ]

    if max_eta is not None:
        candidates = [
            item
            for item in candidates
            if item.eta.eta_minutes is not None and item.eta.eta_minutes <= max_eta
        ]

    total = len(candidates)
    paginated = candidates[offset : offset + limit]
    return RestaurantListResponse(
        items=paginated,
        total=total,
        limit=limit,
        offset=offset,
    )


def get_restaurant_by_id(
    db: Session,
    restaurant_id: int | str,
    *,
    lat: float | None = None,
    lon: float | None = None,
    current_user: User | None = None,
) -> RestaurantResponse:
    """Return a single restaurant with computed delivery ETA (accepts int or 'R001')."""
    restaurant = resolve_restaurant(db, restaurant_id)
    if restaurant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant not found.",
        )

    stats = db.execute(
        select(func.min(Dish.price), func.count(Dish.id)).where(
            Dish.restaurant_id == restaurant.id,
            Dish.availability.is_(True),
        )
    ).one()

    return _build_restaurant_response(
        restaurant,
        request_lat=lat,
        request_lon=lon,
        current_user=current_user,
        min_dish_price=float(stats[0]) if stats[0] is not None else None,
        matching_dishes_count=int(stats[1] or 0),
    )


def get_restaurant_menu(
    db: Session,
    restaurant_id: int | str,
    *,
    is_veg: bool | None = None,
    is_jain_friendly: bool | None = None,
    max_price: float | None = None,
    available_only: bool = True,
    search: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
    current_user: User | None = None,
) -> RestaurantMenuResponse:
    """Return restaurant details and filtered menu items (accepts int or 'R001')."""
    restaurant_resp = get_restaurant_by_id(
        db,
        restaurant_id,
        lat=lat,
        lon=lon,
        current_user=current_user,
    )

    stmt = select(Dish).where(Dish.restaurant_id == restaurant_resp.id)
    if available_only:
        stmt = stmt.where(Dish.availability.is_(True))
    if is_veg is True:
        stmt = stmt.where(Dish.is_veg.is_(True))
    elif is_veg is False:
        stmt = stmt.where(Dish.is_veg.is_(False))
    if is_jain_friendly is True:
        stmt = stmt.where(Dish.is_jain_friendly.is_(True), Dish.is_veg.is_(True))
    if max_price is not None:
        stmt = stmt.where(Dish.price <= Decimal(str(max_price)))
    if search:
        stmt = stmt.where(func.lower(Dish.name).like(f"%{search.strip().lower()}%"))

    dishes = db.scalars(stmt.order_by(Dish.rating.desc(), Dish.name.asc())).all()
    items = [_build_dish_response(dish) for dish in dishes]
    return RestaurantMenuResponse(
        restaurant=restaurant_resp,
        items=items,
        total=len(items),
    )
