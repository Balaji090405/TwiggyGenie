"""Per-user preference memory derived strictly from real past orders."""

from __future__ import annotations

from collections import Counter
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models import Dish, Order, OrderItem, User
from app.security.policy import normalize_allergens


def build_user_preference_memory(db: Session, user: User) -> dict[str, Any]:
    """Aggregate a user's own order history into structured preference insights.

    Strictly scoped to ``user.id`` — never mixes data across users.
    """
    orders = (
        db.scalars(
            select(Order)
            .options(joinedload(Order.items).joinedload(OrderItem.dish))
            .where(Order.user_id == user.id, Order.status != "CANCELLED")
            .order_by(Order.created_at.desc())
        )
        .unique()
        .all()
    )

    rest_counts: Counter[tuple[int | None, str]] = Counter()
    dish_counts: Counter[tuple[str | None, str, int | None, str]] = Counter()
    spice_values: list[int] = []
    totals: list[float] = []

    for order in orders:
        totals.append(float(order.total))
        rest_counts[(order.restaurant_id, order.restaurant_name_snapshot)] += 1
        for item in order.items:
            ext_id = item.dish.external_id if item.dish else None
            dish_counts[(ext_id, item.dish_name_snapshot, order.restaurant_id, order.restaurant_name_snapshot)] += item.quantity
            if item.dish is not None:
                try:
                    spice_values.append(int(str(item.dish.spice_level).strip()))
                except (TypeError, ValueError):
                    pass

    favourite_restaurants = [
        {
            "restaurant_id": rid,
            "restaurant_name": name,
            "order_count": cnt,
        }
        for (rid, name), cnt in rest_counts.most_common(5)
    ]

    frequent_dishes = [
        {
            "dish_external_id": ext_id,
            "dish_name": name,
            "restaurant_id": rid,
            "restaurant_name": rname,
            "total_quantity": qty,
        }
        for (ext_id, name, rid, rname), qty in dish_counts.most_common(5)
    ]

    avg_spice = round(sum(spice_values) / len(spice_values), 1) if spice_values else None
    spice_label = None
    if avg_spice is not None:
        if avg_spice < 1.5:
            spice_label = "Mild"
        elif avg_spice < 2.8:
            spice_label = "Medium"
        elif avg_spice < 3.8:
            spice_label = "Zesty"
        else:
            spice_label = "Spicy"

    avg_spend = round(sum(totals) / len(totals), 2) if totals else None
    spend_range = (
        {"min": round(min(totals), 2), "max": round(max(totals), 2), "average": avg_spend}
        if totals
        else None
    )

    usual_prompt = None
    if favourite_restaurants and frequent_dishes:
        top_dish = frequent_dishes[0]
        usual_prompt = (
            f"Your usual {top_dish['dish_name']} from {top_dish['restaurant_name']}?"
        )

    profile = user.profile
    return {
        "user_id": user.id,
        "total_completed_or_active_orders": len(orders),
        "favourite_restaurants": favourite_restaurants,
        "frequent_dishes": frequent_dishes,
        "preferred_spice_level": avg_spice,
        "preferred_spice_label": spice_label,
        "spending_range": spend_range,
        "diet": profile.diet,
        "allergens": normalize_allergens(profile.allergens),
        "default_budget": float(profile.default_budget) if profile.default_budget is not None else None,
        "usual_suggestion": usual_prompt,
    }
