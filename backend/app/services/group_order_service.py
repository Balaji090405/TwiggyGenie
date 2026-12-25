"""Group ordering business logic: secure share tokens, per-participant safety, owner confirmation."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import secrets
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.models import (
    Dish,
    GroupOrder,
    GroupOrderItem,
    GroupOrderParticipant,
    Order,
    OrderItem,
    Restaurant,
    User,
)
from app.schemas.order import OrderResponse
from app.security.policy import (
    check_diet_allowed,
    find_allergen_conflicts,
    normalize_allergens,
    sanitize_untrusted_text,
)
from app.services.cart_service import resolve_dish, validate_dish_for_user
from app.services.eta_service import calculate_eta
from app.services.order_service import build_order_response

GROUP_TTL_HOURS = 2


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _to_money(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _load_group(db: Session, share_token: str) -> GroupOrder:
    group = db.scalar(
        select(GroupOrder)
        .options(
            joinedload(GroupOrder.restaurant),
            joinedload(GroupOrder.participants),
            joinedload(GroupOrder.items).joinedload(GroupOrderItem.dish),
            joinedload(GroupOrder.items).joinedload(GroupOrderItem.participant),
        )
        .where(GroupOrder.share_token == share_token.strip())
    )
    if group is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group order not found.",
        )
    return group


def _ensure_not_expired(group: GroupOrder) -> None:
    if group.status == "OPEN" and _ensure_utc(group.expires_at) <= _utcnow():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This group order link has expired.",
        )


def _build_snapshot(group: GroupOrder) -> dict[str, Any]:
    return {
        "restaurant_id": group.restaurant_id,
        "items": sorted(
            [
                {
                    "participant_id": it.participant_id,
                    "dish_id": it.dish_id,
                    "quantity": it.quantity,
                    "unit_price": str(_to_money(Decimal(it.dish.price))),
                }
                for it in group.items
            ],
            key=lambda e: (e["participant_id"], e["dish_id"]),
        ),
    }


def serialize_group(group: GroupOrder, *, viewer: User) -> dict[str, Any]:
    """Serialize a group order with participant-level items, totals, and safety warnings."""
    settings = get_settings()
    subtotal = Decimal("0.00")
    max_prep = 0
    warnings: list[str] = []
    items_out: list[dict[str, Any]] = []

    for it in group.items:
        dish = it.dish
        part = it.participant
        unit_price = _to_money(Decimal(dish.price))
        line_total = _to_money(unit_price * it.quantity)
        subtotal += line_total
        max_prep = max(max_prep, dish.prep_time)

        # Warn if a dish conflicts with any other participant's allergens (for sharing awareness).
        shared_conflicts: list[str] = []
        for other in group.participants:
            if other.id == part.id:
                continue
            conf = find_allergen_conflicts(other.allergens, dish.allergens)
            if conf:
                shared_conflicts.append(f"{other.display_name}: {', '.join(conf)}")
        if shared_conflicts:
            warnings.append(
                f"{sanitize_untrusted_text(dish.name)} (added by {part.display_name}) contains allergens for {', '.join(shared_conflicts)}."
            )

        items_out.append(
            {
                "id": it.id,
                "participant_id": part.id,
                "participant_user_id": part.user_id,
                "participant_name": part.display_name,
                "dish_id": dish.id,
                "dish_external_id": dish.external_id,
                "dish_name": sanitize_untrusted_text(dish.name),
                "unit_price": float(unit_price),
                "quantity": it.quantity,
                "line_total": float(line_total),
                "is_veg": dish.is_veg,
                "is_jain_friendly": dish.is_jain_friendly,
                "allergens": list(dish.allergens or []),
                "can_remove": viewer.id in (group.owner_id, part.user_id),
            }
        )

    delivery_fee = (
        _to_money(Decimal(str(settings.delivery_fee))) if items_out else Decimal("0.00")
    )
    total = _to_money(subtotal + delivery_fee)

    return {
        "id": group.id,
        "share_token": group.share_token,
        "share_path": f"/?group={group.share_token}",
        "title": group.title,
        "owner_id": group.owner_id,
        "is_owner": viewer.id == group.owner_id,
        "restaurant_id": group.restaurant_id,
        "restaurant_external_id": group.restaurant.external_id if group.restaurant else None,
        "restaurant_name": sanitize_untrusted_text(group.restaurant.name) if group.restaurant else None,
        "status": group.status,
        "order_id": group.order_id,
        "expires_at": _ensure_utc(group.expires_at).isoformat(),
        "participants": [
            {
                "id": p.id,
                "user_id": p.user_id,
                "display_name": p.display_name,
                "diet": p.diet,
                "allergens": list(p.allergens or []),
                "is_owner": p.user_id == group.owner_id,
            }
            for p in group.participants
        ],
        "items": items_out,
        "subtotal": float(subtotal),
        "delivery_fee": float(delivery_fee),
        "total": float(total),
        "high_value_confirmation_required": float(total) > settings.high_value_order_threshold,
        "warnings": warnings,
    }


def create_group_order(
    db: Session,
    owner: User,
    *,
    title: str = "Group Order",
    restaurant_id: int | str | None = None,
) -> dict[str, Any]:
    """Create a new group order with a secure share token and auto-join the owner."""
    rest: Restaurant | None = None
    if restaurant_id is not None:
        if isinstance(restaurant_id, int) or str(restaurant_id).isdigit():
            rest = db.get(Restaurant, int(restaurant_id))
        else:
            rest = db.scalar(
                select(Restaurant).where(
                    Restaurant.external_id == str(restaurant_id).strip().upper()
                )
            )
        if rest is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Restaurant not found.",
            )
        if not rest.is_open:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot start a group order at a closed restaurant.",
            )

    now = _utcnow()
    group = GroupOrder(
        share_token=secrets.token_urlsafe(24),
        title=sanitize_untrusted_text(title)[:160] or "Group Order",
        owner_id=owner.id,
        restaurant_id=rest.id if rest else None,
        status="OPEN",
        expires_at=now + timedelta(hours=GROUP_TTL_HOURS),
        created_at=now,
    )
    db.add(group)
    db.flush()
    db.add(
        GroupOrderParticipant(
            group_order_id=group.id,
            user_id=owner.id,
            display_name=owner.name,
            diet=owner.profile.diet,
            allergens=normalize_allergens(owner.profile.allergens),
        )
    )
    db.commit()
    return serialize_group(_load_group(db, group.share_token), viewer=owner)


def list_user_groups(db: Session, user: User) -> list[dict[str, Any]]:
    """List group orders owned by or joined by the authenticated user."""
    group_ids = db.scalars(
        select(GroupOrder.id)
        .outerjoin(GroupOrderParticipant, GroupOrder.id == GroupOrderParticipant.group_order_id)
        .where(
            or_(
                GroupOrder.owner_id == user.id,
                GroupOrderParticipant.user_id == user.id,
            )
        )
        .distinct()
        .order_by(GroupOrder.created_at.desc())
    ).all()
    if not group_ids:
        return []
    groups = (
        db.scalars(
            select(GroupOrder)
            .options(
                joinedload(GroupOrder.restaurant),
                joinedload(GroupOrder.participants),
                joinedload(GroupOrder.items).joinedload(GroupOrderItem.dish),
                joinedload(GroupOrder.items).joinedload(GroupOrderItem.participant),
            )
            .where(GroupOrder.id.in_(group_ids))
            .order_by(GroupOrder.created_at.desc())
        )
        .unique()
        .all()
    )
    return [serialize_group(g, viewer=user) for g in groups]


def join_group_order(db: Session, user: User, share_token: str) -> dict[str, Any]:
    """Add the authenticated user as a participant (idempotent — prevents duplicates)."""
    group = _load_group(db, share_token)
    _ensure_not_expired(group)
    if group.status not in ("OPEN", "PREVIEWED"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot join a group order in status '{group.status}'.",
        )
    existing = next((p for p in group.participants if p.user_id == user.id), None)
    if existing is None:
        db.add(
            GroupOrderParticipant(
                group_order_id=group.id,
                user_id=user.id,
                display_name=user.name,
                diet=user.profile.diet,
                allergens=normalize_allergens(user.profile.allergens),
            )
        )
        db.commit()
    return serialize_group(_load_group(db, share_token), viewer=user)


def _require_participant(group: GroupOrder, user: User) -> GroupOrderParticipant:
    part = next((p for p in group.participants if p.user_id == user.id), None)
    if part is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Join the group order before viewing or modifying items.",
        )
    return part


def get_group_order_for_user(db: Session, user: User, share_token: str) -> dict[str, Any]:
    """Return a group order if the authenticated user is a participant or owner."""
    group = _load_group(db, share_token)
    _require_participant(group, user)
    return serialize_group(group, viewer=user)


def add_group_order_item(
    db: Session,
    user: User,
    *,
    share_token: str,
    dish_id: int | str,
    quantity: int = 1,
) -> dict[str, Any]:
    """Add a dish to the group order under the authenticated participant's policy."""
    group = _load_group(db, share_token)
    _ensure_not_expired(group)
    if group.status not in ("OPEN", "PREVIEWED"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot modify a group order in status '{group.status}'.",
        )
    part = _require_participant(group, user)

    dish = resolve_dish(db, dish_id)
    if dish is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dish not found.")

    restaurant = dish.restaurant
    # Enforce participant's own dietary & allergen restrictions plus open/availability.
    validate_dish_for_user(user=user, restaurant=restaurant, dish=dish)

    if group.restaurant_id is not None and group.restaurant_id != restaurant.id and group.items:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="All items in a group order must come from the same restaurant.",
        )

    group.restaurant_id = restaurant.id
    # Invalidate any stale preview whenever items change.
    group.status = "OPEN"
    group.confirmation_token_hash = None
    group.confirmation_snapshot = None
    group.confirmation_total = None
    group.confirmation_expires_at = None

    existing = next(
        (it for it in group.items if it.participant_id == part.id and it.dish_id == dish.id),
        None,
    )
    if existing is not None:
        new_qty = existing.quantity + quantity
        if new_qty > 50:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Maximum quantity per dish per participant is 50.",
            )
        existing.quantity = new_qty
    else:
        db.add(
            GroupOrderItem(
                group_order_id=group.id,
                participant_id=part.id,
                dish_id=dish.id,
                quantity=quantity,
            )
        )
    db.commit()
    return serialize_group(_load_group(db, share_token), viewer=user)


def remove_group_order_item(
    db: Session,
    user: User,
    *,
    share_token: str,
    item_id: int,
) -> dict[str, Any]:
    """Allow only the item's owner or the group owner to remove an item."""
    group = _load_group(db, share_token)
    _ensure_not_expired(group)
    if group.status not in ("OPEN", "PREVIEWED"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot modify a finalized group order.",
        )
    item = next((it for it in group.items if it.id == item_id), None)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Group item not found.")
    if user.id != group.owner_id and user.id != item.participant.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only remove your own items from a group order.",
        )

    db.delete(item)
    group.status = "OPEN"
    group.confirmation_token_hash = None
    group.confirmation_snapshot = None
    group.confirmation_total = None
    group.confirmation_expires_at = None
    db.commit()
    return serialize_group(_load_group(db, share_token), viewer=user)


def preview_group_order(db: Session, owner: User, share_token: str) -> dict[str, Any]:
    """Owner-only preview verifying every participant's dietary & allergen rules."""
    group = _load_group(db, share_token)
    _ensure_not_expired(group)
    if group.owner_id != owner.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the group order owner can preview and place the order.",
        )
    if not group.items or group.restaurant_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Group order has no items yet.",
        )
    restaurant = db.get(Restaurant, group.restaurant_id)
    if restaurant is None or not restaurant.is_open:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Restaurant is closed or unavailable.",
        )

    # Re-validate every item against its own participant's diet and allergens.
    for it in group.items:
        if not it.dish.availability:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Dish '{it.dish.name}' is currently unavailable.",
            )
        diet_ok, reason = check_diet_allowed(it.participant.diet, it.dish)
        if not diet_ok:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=reason)
        conflicts = find_allergen_conflicts(it.participant.allergens, it.dish.allergens)
        if conflicts:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Item '{it.dish.name}' conflicts with {it.participant.display_name}'s allergens: {', '.join(conflicts)}.",
            )

    summary = serialize_group(group, viewer=owner)
    snapshot = _build_snapshot(group)
    settings = get_settings()
    raw_token = secrets.token_urlsafe(32)
    now = _utcnow()
    expires_at = now + timedelta(minutes=max(1, settings.order_confirmation_ttl_minutes))

    group.status = "PREVIEWED"
    group.confirmation_token_hash = _hash_token(raw_token)
    group.confirmation_snapshot = snapshot
    group.confirmation_total = _to_money(Decimal(str(summary["total"])))
    group.confirmation_expires_at = expires_at
    db.commit()

    return {
        "confirmation_id": raw_token,
        "expires_at": expires_at.isoformat(),
        "group": summary,
        "confirmation_required": True,
        "high_value_confirmation_required": summary["high_value_confirmation_required"],
    }


def confirm_group_order(
    db: Session,
    owner: User,
    *,
    share_token: str,
    confirmation_id: str,
) -> OrderResponse:
    """Owner-only atomic confirmation converting a group order into a real Order."""
    group = _load_group(db, share_token)
    if group.owner_id != owner.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the group order owner can confirm and place the order.",
        )
    if group.status != "PREVIEWED" or not group.confirmation_token_hash:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Call preview before confirming the group order.",
        )
    token_hash = _hash_token(confirmation_id.strip())
    if token_hash != group.confirmation_token_hash:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid confirmation ID for this group order.",
        )
    now = _utcnow()
    if group.confirmation_expires_at is None or _ensure_utc(group.confirmation_expires_at) <= now:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Group confirmation ID has expired. Call preview again.",
        )

    # Atomic state transition prevents double-placing the group order.
    res = db.execute(
        update(GroupOrder)
        .where(
            GroupOrder.id == group.id,
            GroupOrder.owner_id == owner.id,
            GroupOrder.status == "PREVIEWED",
            GroupOrder.confirmation_token_hash == token_hash,
        )
        .values(status="PLACED", confirmation_token_hash=None)
        .execution_options(synchronize_session=False)
    )
    if res.rowcount != 1:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Group order was already placed or modified concurrently.",
        )

    try:
        group = _load_group(db, share_token)
        if _build_snapshot(group) != group.confirmation_snapshot:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Group cart changed after preview. Please preview again.",
            )
        restaurant = db.get(Restaurant, group.restaurant_id) if group.restaurant_id else None
        if restaurant is None or not restaurant.is_open:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Restaurant is closed or unavailable.",
            )

        settings = get_settings()
        subtotal = Decimal("0.00")
        max_prep = 0
        order_items: list[OrderItem] = []
        for it in group.items:
            dish = it.dish
            if not dish.availability:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Dish '{dish.name}' unavailable.")
            diet_ok, reason = check_diet_allowed(it.participant.diet, dish)
            if not diet_ok:
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=reason)
            conflicts = find_allergen_conflicts(it.participant.allergens, dish.allergens)
            if conflicts:
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"Allergen conflict for {it.participant.display_name}.")
            unit_price = _to_money(Decimal(dish.price))
            line_total = _to_money(unit_price * it.quantity)
            subtotal += line_total
            max_prep = max(max_prep, dish.prep_time)
            order_items.append(
                OrderItem(
                    dish_id=dish.id,
                    dish_name_snapshot=f"{sanitize_untrusted_text(dish.name)} ({it.participant.display_name})",
                    unit_price_snapshot=unit_price,
                    quantity=it.quantity,
                    line_total_snapshot=line_total,
                )
            )

        delivery_fee = _to_money(Decimal(str(settings.delivery_fee)))
        total = _to_money(subtotal + delivery_fee)
        if group.confirmation_total is None or total != _to_money(Decimal(group.confirmation_total)):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Group order total changed after preview.",
            )

        eta = calculate_eta(
            prep_time_minutes=max_prep or restaurant.average_prep_time,
            restaurant_lat=restaurant.latitude,
            restaurant_lon=restaurant.longitude,
            profile_lat=owner.profile.latitude,
            profile_lon=owner.profile.longitude,
            city=owner.profile.city or None,
            restaurant_city=restaurant.city,
        )
        order = Order(
            user_id=owner.id,
            restaurant_id=restaurant.id,
            restaurant_name_snapshot=sanitize_untrusted_text(restaurant.name),
            status="PLACED",
            delivery_address=sanitize_untrusted_text(owner.profile.address),
            subtotal=subtotal,
            delivery_fee=delivery_fee,
            total=total,
            estimated_eta_minutes=eta.eta_minutes,
            distance_km=eta.distance_km,
            status_updated_at=now,
            items=order_items,
        )
        db.add(order)
        db.flush()
        group.order_id = order.id
        db.commit()

        loaded = db.scalar(
            select(Order)
            .options(joinedload(Order.restaurant), joinedload(Order.items).joinedload(OrderItem.dish))
            .where(Order.id == order.id)
        )
        return build_order_response(loaded or order)
    except Exception:
        db.rollback()
        raise
