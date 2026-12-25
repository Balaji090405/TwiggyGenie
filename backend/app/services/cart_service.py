"""Authenticated shopping cart service with strict server-side policy enforcement."""

from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.models import Cart, CartItem, Dish, Restaurant, User
from app.schemas.cart import CartItemResponse, CartResponse
from app.security.policy import (
    check_diet_allowed,
    find_allergen_conflicts,
    sanitize_untrusted_text,
)
from app.services.eta_service import calculate_eta


def _to_money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def validate_dish_for_user(
    *,
    user: User,
    restaurant: Restaurant,
    dish: Dish,
) -> None:
    """Enforce restaurant open status, dish availability, diet, and allergen rules.

    Descriptions are intentionally never consulted here.
    """
    if not restaurant.is_open:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Restaurant '{sanitize_untrusted_text(restaurant.name)}' is currently closed.",
        )

    if not dish.availability:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Dish '{sanitize_untrusted_text(dish.name)}' is currently unavailable.",
        )

    profile = user.profile
    diet_ok, diet_reason = check_diet_allowed(profile.diet, dish)
    if not diet_ok:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=diet_reason,
        )

    conflicts = find_allergen_conflicts(profile.allergens, dish.allergens)
    if conflicts:
        conflict_list = ", ".join(conflicts)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"Dish '{sanitize_untrusted_text(dish.name)}' contains restricted "
                f"allergen(s): {conflict_list}."
            ),
        )


def _load_user_cart(db: Session, user_id: int) -> Cart | None:
    return db.scalar(
        select(Cart)
        .options(
            joinedload(Cart.restaurant),
            joinedload(Cart.items).joinedload(CartItem.dish),
        )
        .where(Cart.user_id == user_id)
    )


def _get_or_create_cart(db: Session, user_id: int) -> Cart:
    cart = _load_user_cart(db, user_id)
    if cart is None:
        cart = Cart(user_id=user_id, restaurant_id=None)
        db.add(cart)
        db.flush()
    return cart


def build_cart_response(
    cart: Cart | None,
    user: User,
    *,
    request_lat: float | None = None,
    request_lon: float | None = None,
) -> CartResponse:
    """Recompute cart subtotal, delivery fee, total, and ETA strictly on the backend."""
    if cart is None or not cart.items:
        return CartResponse(
            id=cart.id if cart else None,
            restaurant_id=None,
            restaurant_name=None,
            items=[],
            subtotal=0.0,
            delivery_fee=0.0,
            total=0.0,
            estimated_eta_minutes=None,
            distance_km=None,
        )

    settings = get_settings()
    items_resp: list[CartItemResponse] = []
    subtotal = Decimal("0.00")
    max_prep = 0

    for item in cart.items:
        dish = item.dish
        unit_price = _to_money(Decimal(dish.price))
        line_total = _to_money(unit_price * item.quantity)
        subtotal += line_total
        max_prep = max(max_prep, dish.prep_time)
        items_resp.append(
            CartItemResponse(
                id=item.id,
                dish_id=dish.id,
                dish_external_id=dish.external_id,
                dish_name=sanitize_untrusted_text(dish.name),
                unit_price=float(unit_price),
                quantity=item.quantity,
                line_total=float(line_total),
                is_veg=dish.is_veg,
                is_jain_friendly=dish.is_jain_friendly,
                allergens=list(dish.allergens or []),
                prep_time=dish.prep_time,
                availability=dish.availability,
            )
        )

    subtotal = _to_money(subtotal)
    delivery_fee = _to_money(Decimal(str(settings.delivery_fee)))
    total = _to_money(subtotal + delivery_fee)

    eta_minutes: int | None = None
    distance_km: float | None = None
    restaurant = cart.restaurant
    if restaurant is not None:
        eta = calculate_eta(
            prep_time_minutes=max_prep or restaurant.average_prep_time,
            restaurant_lat=restaurant.latitude,
            restaurant_lon=restaurant.longitude,
            request_lat=request_lat,
            request_lon=request_lon,
            profile_lat=user.profile.latitude,
            profile_lon=user.profile.longitude,
            city=user.profile.city or None,
            restaurant_city=restaurant.city,
        )
        eta_minutes = eta.eta_minutes
        distance_km = eta.distance_km

    return CartResponse(
        id=cart.id,
        restaurant_id=cart.restaurant_id,
        restaurant_external_id=restaurant.external_id if restaurant else None,
        restaurant_name=sanitize_untrusted_text(restaurant.name) if restaurant else None,
        items=items_resp,
        subtotal=float(subtotal),
        delivery_fee=float(delivery_fee),
        total=float(total),
        estimated_eta_minutes=eta_minutes,
        distance_km=distance_km,
    )


def get_cart(db: Session, user: User) -> CartResponse:
    """Retrieve the authenticated user's cart with recalculated totals."""
    cart = _load_user_cart(db, user.id)
    return build_cart_response(cart, user)


def resolve_dish(db: Session, dish_id: int | str) -> Dish | None:
    """Resolve a dish by integer primary key or external_id (e.g. 'D0001')."""
    base = select(Dish).options(joinedload(Dish.restaurant))
    if isinstance(dish_id, int):
        return db.scalar(base.where(Dish.id == dish_id))
    cleaned = str(dish_id).strip()
    if not cleaned:
        return None
    if cleaned.isdigit():
        return db.scalar(base.where(Dish.id == int(cleaned)))
    return db.scalar(base.where(func.upper(Dish.external_id) == cleaned.upper()))


def add_cart_item(
    db: Session,
    user: User,
    *,
    dish_id: int | str,
    quantity: int,
) -> CartResponse:
    """Add or increment a dish in the authenticated user's cart (accepts int or 'D0001')."""
    dish = resolve_dish(db, dish_id)
    if dish is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Dish not found.",
        )

    restaurant = dish.restaurant
    validate_dish_for_user(user=user, restaurant=restaurant, dish=dish)

    cart = _get_or_create_cart(db, user.id)

    if cart.restaurant_id is not None and cart.restaurant_id != restaurant.id and cart.items:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Your cart already contains items from another restaurant. "
                "Clear your cart before adding items from a different restaurant."
            ),
        )

    cart.restaurant_id = restaurant.id
    existing = next((item for item in cart.items if item.dish_id == dish.id), None)
    if existing is not None:
        new_quantity = existing.quantity + quantity
        if new_quantity > 50:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Maximum quantity per dish in cart is 50.",
            )
        existing.quantity = new_quantity
    else:
        cart.items.append(CartItem(cart_id=cart.id, dish_id=dish.id, quantity=quantity))

    db.commit()
    db.expire_all()
    return get_cart(db, user)


def update_cart_item_quantity(
    db: Session,
    user: User,
    *,
    item_id: int,
    quantity: int,
) -> CartResponse:
    """Update quantity of an item owned by the authenticated user (0 removes it)."""
    cart_item = db.scalar(
        select(CartItem)
        .join(Cart, CartItem.cart_id == Cart.id)
        .options(
            joinedload(CartItem.cart),
            joinedload(CartItem.dish).joinedload(Dish.restaurant),
        )
        .where(CartItem.id == item_id, Cart.user_id == user.id)
    )
    if cart_item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cart item not found.",
        )

    cart = cart_item.cart
    if quantity == 0:
        db.delete(cart_item)
        db.flush()
        remaining = db.scalar(select(CartItem.id).where(CartItem.cart_id == cart.id))
        if remaining is None:
            cart.restaurant_id = None
    else:
        validate_dish_for_user(
            user=user,
            restaurant=cart_item.dish.restaurant,
            dish=cart_item.dish,
        )
        cart_item.quantity = quantity

    db.commit()
    db.expire_all()
    return get_cart(db, user)


def delete_cart_item(db: Session, user: User, *, item_id: int) -> CartResponse:
    """Delete a single item owned by the authenticated user."""
    return update_cart_item_quantity(db, user, item_id=item_id, quantity=0)


def clear_cart(db: Session, user: User) -> CartResponse:
    """Remove all items from the authenticated user's cart."""
    cart = _load_user_cart(db, user.id)
    if cart is not None:
        cart.items.clear()
        cart.restaurant_id = None
        db.commit()
        db.expire_all()
    return get_cart(db, user)
