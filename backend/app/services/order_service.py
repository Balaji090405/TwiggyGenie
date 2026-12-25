"""Order creation, ownership enforcement, cancellation, and lifecycle services."""

from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.models import (
    CANCELLABLE_STATUSES,
    Cart,
    CartItem,
    ORDER_LIFECYCLE_SEQUENCE,
    Order,
    OrderItem,
    Restaurant,
    User,
)
from app.schemas.order import OrderCreateRequest, OrderItemResponse, OrderResponse
from app.security.policy import sanitize_untrusted_text
from app.services.cart_service import validate_dish_for_user
from app.services.eta_service import calculate_eta

ALLOWED_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "PLACED": ("ACCEPTED", "CANCELLED"),
    "ACCEPTED": ("PREPARING", "CANCELLED"),
    "PREPARING": ("OUT_FOR_DELIVERY",),
    "OUT_FOR_DELIVERY": ("DELIVERED",),
    "DELIVERED": (),
    "CANCELLED": (),
}

_NEXT_LIFECYCLE_STATE: dict[str, str] = {
    ORDER_LIFECYCLE_SEQUENCE[i]: ORDER_LIFECYCLE_SEQUENCE[i + 1]
    for i in range(len(ORDER_LIFECYCLE_SEQUENCE) - 1)
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _to_money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def build_order_response(order: Order) -> OrderResponse:
    """Serialize an Order with its immutable OrderItem snapshots."""
    return OrderResponse(
        id=order.id,
        restaurant_id=order.restaurant_id,
        restaurant_external_id=order.restaurant.external_id if order.restaurant else None,
        restaurant_name_snapshot=order.restaurant_name_snapshot,
        status=order.status,
        delivery_address=order.delivery_address,
        subtotal=float(order.subtotal),
        delivery_fee=float(order.delivery_fee),
        total=float(order.total),
        estimated_eta_minutes=order.estimated_eta_minutes,
        distance_km=order.distance_km,
        status_updated_at=order.status_updated_at,
        created_at=order.created_at,
        items=[
            OrderItemResponse(
                id=item.id,
                dish_id=item.dish_id,
                dish_external_id=item.dish.external_id if item.dish else None,
                dish_name_snapshot=item.dish_name_snapshot,
                unit_price_snapshot=float(item.unit_price_snapshot),
                quantity=item.quantity,
                line_total_snapshot=float(item.line_total_snapshot),
            )
            for item in order.items
        ],
    )


def create_order_from_cart(
    db: Session,
    user: User,
    payload: OrderCreateRequest,
    *,
    commit: bool = True,
) -> OrderResponse:
    """Convert the authenticated user's cart into an Order atomically."""
    cart = db.scalar(
        select(Cart)
        .options(
            joinedload(Cart.restaurant),
            joinedload(Cart.items).joinedload(CartItem.dish),
        )
        .where(Cart.user_id == user.id)
    )
    if cart is None or not cart.items or cart.restaurant_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Your cart is empty.",
        )

    restaurant = db.get(Restaurant, cart.restaurant_id)
    if restaurant is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The restaurant associated with your cart is no longer available.",
        )
    if not restaurant.is_open:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Restaurant '{sanitize_untrusted_text(restaurant.name)}' is currently "
                "closed and cannot accept orders."
            ),
        )

    subtotal = Decimal("0.00")
    max_prep = 0
    order_items: list[OrderItem] = []

    for cart_item in cart.items:
        dish = cart_item.dish
        # Re-enforce availability, restaurant status, diet, and allergen rules at checkout.
        validate_dish_for_user(user=user, restaurant=restaurant, dish=dish)

        unit_price = _to_money(Decimal(dish.price))
        line_total = _to_money(unit_price * cart_item.quantity)
        subtotal += line_total
        max_prep = max(max_prep, dish.prep_time)

        order_items.append(
            OrderItem(
                dish_id=dish.id,
                dish_name_snapshot=sanitize_untrusted_text(dish.name),
                unit_price_snapshot=unit_price,
                quantity=cart_item.quantity,
                line_total_snapshot=line_total,
            )
        )

    settings = get_settings()
    subtotal = _to_money(subtotal)
    delivery_fee = _to_money(Decimal(str(settings.delivery_fee)))
    total = _to_money(subtotal + delivery_fee)

    eta = calculate_eta(
        prep_time_minutes=max_prep or restaurant.average_prep_time,
        restaurant_lat=restaurant.latitude,
        restaurant_lon=restaurant.longitude,
        request_lat=payload.latitude,
        request_lon=payload.longitude,
        profile_lat=user.profile.latitude,
        profile_lon=user.profile.longitude,
        city=user.profile.city or None,
        restaurant_city=restaurant.city,
    )

    delivery_address = (
        payload.delivery_address.strip()
        if payload.delivery_address is not None
        else user.profile.address
    )
    now = _utcnow()

    order = Order(
        user_id=user.id,
        restaurant_id=restaurant.id,
        restaurant_name_snapshot=sanitize_untrusted_text(restaurant.name),
        status="PLACED",
        delivery_address=sanitize_untrusted_text(delivery_address),
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        total=total,
        estimated_eta_minutes=eta.eta_minutes,
        distance_km=eta.distance_km,
        status_updated_at=now,
        items=order_items,
    )
    db.add(order)

    # Clear cart within the same transaction.
    cart.items.clear()
    cart.restaurant_id = None

    if commit:
        db.commit()
    else:
        db.flush()
    loaded = db.scalar(
        select(Order)
        .options(
            joinedload(Order.restaurant),
            joinedload(Order.items).joinedload(OrderItem.dish),
        )
        .where(Order.id == order.id)
    )
    return build_order_response(loaded or order)


def list_user_orders(db: Session, user: User) -> list[OrderResponse]:
    """List only orders belonging to the authenticated user (newest first)."""
    orders = db.scalars(
        select(Order)
        .options(
            joinedload(Order.restaurant),
            joinedload(Order.items).joinedload(OrderItem.dish),
        )
        .where(Order.user_id == user.id)
        .order_by(Order.created_at.desc(), Order.id.desc())
    ).unique().all()
    return [build_order_response(order) for order in orders]


def get_user_order(db: Session, user: User, order_id: int) -> OrderResponse:
    """Fetch a single order owned by the authenticated user (404 otherwise)."""
    order = db.scalar(
        select(Order)
        .options(
            joinedload(Order.restaurant),
            joinedload(Order.items).joinedload(OrderItem.dish),
        )
        .where(Order.id == order_id, Order.user_id == user.id)
    )
    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found.",
        )
    return build_order_response(order)


def transition_order_status(
    db: Session,
    order: Order,
    target_status: str,
) -> Order:
    """Transition an order according to explicit lifecycle rules."""
    allowed = ALLOWED_TRANSITIONS.get(order.status, ())
    if target_status not in allowed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Cannot transition order from '{order.status}' to '{target_status}'."
            ),
        )
    order.status = target_status
    order.status_updated_at = _utcnow()
    db.add(order)
    db.commit()
    db.refresh(order)
    return order


def advance_order_next_status(db: Session, order: Order) -> Order | None:
    """Advance an active order by one step along the lifecycle sequence."""
    next_status = _NEXT_LIFECYCLE_STATE.get(order.status)
    if next_status is None:
        return None
    return transition_order_status(db, order, next_status)


def cancel_user_order(db: Session, user: User, order_id: int) -> OrderResponse:
    """Cancel an order owned by the authenticated user if status permits."""
    order = db.scalar(
        select(Order)
        .options(
            joinedload(Order.restaurant),
            joinedload(Order.items).joinedload(OrderItem.dish),
        )
        .where(Order.id == order_id, Order.user_id == user.id)
    )
    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found.",
        )
    if order.status not in CANCELLABLE_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Order cannot be cancelled while in status '{order.status}'. "
                f"Cancellation is allowed only in: {', '.join(sorted(CANCELLABLE_STATUSES))}."
            ),
        )

    order = transition_order_status(db, order, "CANCELLED")
    return build_order_response(order)


def advance_due_orders(interval_seconds: float, db_session_factory=None) -> int:
    """Advance all active orders whose status age meets the configured interval."""
    from app.database import SessionLocal

    session_factory = db_session_factory or SessionLocal
    now = _utcnow()
    advanced_count = 0

    with session_factory() as db:
        active_orders = db.scalars(
            select(Order).where(
                Order.status.in_(tuple(_NEXT_LIFECYCLE_STATE.keys()))
            )
        ).all()

        for order in active_orders:
            updated_at = order.status_updated_at
            if updated_at.tzinfo is None:
                updated_at = updated_at.replace(tzinfo=timezone.utc)
            elapsed = (now - updated_at).total_seconds()
            if elapsed >= interval_seconds:
                next_status = _NEXT_LIFECYCLE_STATE.get(order.status)
                if next_status is not None:
                    order.status = next_status
                    order.status_updated_at = now
                    advanced_count += 1

        if advanced_count:
            db.commit()

    return advanced_count
