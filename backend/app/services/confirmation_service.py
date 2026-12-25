"""Single-use, expiring order confirmation service for preview -> place_order safety."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import secrets
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.models import Cart, CartItem, OrderConfirmation, Restaurant, User
from app.schemas.order import OrderCreateRequest, OrderResponse
from app.security.policy import sanitize_untrusted_text
from app.services.cart_service import build_cart_response, validate_dish_for_user
from app.services.order_service import create_order_from_cart


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _to_money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def hash_confirmation_token(raw_token: str) -> str:
    """Compute SHA-256 hex digest of a raw confirmation token."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def build_cart_snapshot(cart: Cart) -> dict[str, Any]:
    """Build a canonical snapshot bound to restaurant, dish IDs, quantities, and prices."""
    items = sorted(
        [
            {
                "dish_id": item.dish_id,
                "quantity": item.quantity,
                "unit_price": str(_to_money(Decimal(item.dish.price))),
            }
            for item in cart.items
        ],
        key=lambda entry: entry["dish_id"],
    )
    return {
        "restaurant_id": cart.restaurant_id,
        "items": items,
    }


def _load_cart_with_dishes(db: Session, user_id: int) -> Cart | None:
    return db.scalar(
        select(Cart)
        .options(
            joinedload(Cart.restaurant),
            joinedload(Cart.items).joinedload(CartItem.dish),
        )
        .where(Cart.user_id == user_id)
    )


@dataclass(frozen=True)
class OrderPreviewResult:
    confirmation_id: str
    expires_at: datetime
    restaurant_id: int
    restaurant_name: str
    items: list[dict[str, Any]]
    subtotal: float
    delivery_fee: float
    total: float
    delivery_eta_minutes: int | None
    distance_km: float | None
    delivery_instructions: str
    confirmation_required: bool = True
    high_value_confirmation_required: bool = False


def create_order_preview(
    db: Session,
    user: User,
    *,
    delivery_instructions: str | None = None,
) -> OrderPreviewResult:
    """Validate cart, compute server-side pricing/ETA, and persist a hashed confirmation."""
    cart = _load_cart_with_dishes(db, user.id)
    if cart is None or not cart.items or cart.restaurant_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Your cart is empty. Add items before previewing an order.",
        )

    restaurant = db.get(Restaurant, cart.restaurant_id)
    if restaurant is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The restaurant for your cart is no longer available.",
        )

    for cart_item in cart.items:
        validate_dish_for_user(
            user=user,
            restaurant=restaurant,
            dish=cart_item.dish,
        )

    cart_summary = build_cart_response(cart, user)
    snapshot = build_cart_snapshot(cart)
    total_decimal = _to_money(Decimal(str(cart_summary.total)))
    safe_instructions = sanitize_untrusted_text(delivery_instructions)[:500]

    settings = get_settings()
    raw_token = secrets.token_urlsafe(32)
    token_hash = hash_confirmation_token(raw_token)
    now = _utcnow()
    expires_at = now + timedelta(minutes=max(1, settings.order_confirmation_ttl_minutes))

    confirmation = OrderConfirmation(
        user_id=user.id,
        confirmation_token_hash=token_hash,
        cart_snapshot=snapshot,
        total_amount=total_decimal,
        delivery_instructions=safe_instructions,
        expires_at=expires_at,
        consumed_at=None,
        created_at=now,
    )
    db.add(confirmation)
    db.commit()

    return OrderPreviewResult(
        confirmation_id=raw_token,
        expires_at=expires_at,
        restaurant_id=restaurant.id,
        restaurant_name=sanitize_untrusted_text(restaurant.name),
        items=[item.model_dump() for item in cart_summary.items],
        subtotal=cart_summary.subtotal,
        delivery_fee=cart_summary.delivery_fee,
        total=cart_summary.total,
        delivery_eta_minutes=cart_summary.estimated_eta_minutes,
        distance_km=cart_summary.distance_km,
        delivery_instructions=safe_instructions,
        confirmation_required=True,
        high_value_confirmation_required=(
            cart_summary.total > settings.high_value_order_threshold
        ),
    )


def confirm_and_place_order(
    db: Session,
    user: User,
    *,
    confirmation_id: str,
) -> OrderResponse:
    """Atomically verify & consume a confirmation token and place the order once."""
    if not isinstance(confirmation_id, str) or not confirmation_id.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A valid confirmation_id generated by preview_order is required.",
        )

    cleaned_token = confirmation_id.strip()
    if cleaned_token.lower() in {"true", "false", "yes", "ok", "confirm", "confirmed"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Boolean or literal flags are not valid. Provide the confirmation_id from preview_order.",
        )

    token_hash = hash_confirmation_token(cleaned_token)
    now = _utcnow()

    # Check record first for clear, user-safe error reporting.
    confirmation = db.scalar(
        select(OrderConfirmation).where(
            OrderConfirmation.confirmation_token_hash == token_hash
        )
    )
    if confirmation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Confirmation ID not found. Call preview_order to generate one.",
        )
    if confirmation.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This confirmation ID does not belong to the authenticated user.",
        )
    if confirmation.consumed_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Confirmation ID has already been consumed.",
        )
    if _ensure_utc(confirmation.expires_at) <= now:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Confirmation ID has expired. Please call preview_order again.",
        )

    # Atomic conditional UPDATE prevents replay and concurrent duplicate orders.
    # synchronize_session=False avoids SQLite naive-vs-aware datetime evaluator mismatch
    # and ensures evaluation happens atomically inside SQL on SQLite & PostgreSQL.
    consume_stmt = (
        update(OrderConfirmation)
        .where(
            OrderConfirmation.id == confirmation.id,
            OrderConfirmation.user_id == user.id,
            OrderConfirmation.consumed_at.is_(None),
            OrderConfirmation.expires_at > now,
        )
        .values(consumed_at=now)
        .execution_options(synchronize_session=False)
    )
    consume_result = db.execute(consume_stmt)
    if consume_result.rowcount != 1:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Confirmation ID has already been consumed or expired.",
        )

    try:
        cart = _load_cart_with_dishes(db, user.id)
        if cart is None or not cart.items or cart.restaurant_id is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Your cart is empty or changed after preview_order.",
            )

        current_snapshot = build_cart_snapshot(cart)
        if current_snapshot != confirmation.cart_snapshot:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Your cart contents or prices changed after preview_order. "
                    "Please call preview_order again before placing the order."
                ),
            )

        current_summary = build_cart_response(cart, user)
        current_total = _to_money(Decimal(str(current_summary.total)))
        confirmed_total = _to_money(Decimal(confirmation.total_amount))
        if current_total != confirmed_total:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Order total changed after preview_order. "
                    "Please call preview_order again before placing the order."
                ),
            )

        # Re-validates restaurant open status, dish availability, diet, and allergens.
        order_response = create_order_from_cart(
            db,
            user,
            OrderCreateRequest(),
            commit=False,
        )
        db.commit()
        return order_response
    except Exception:
        db.rollback()
        raise
