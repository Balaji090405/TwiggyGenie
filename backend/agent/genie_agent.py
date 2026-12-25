"""Genie AI ordering assistant powered by the official Twiggy MCP tools."""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from agent.intent_parser import detect_dish_policy_conflict, parse_user_intent
from agent.llm_providers import detect_active_provider, run_groq_tool_loop
from agent.mcp_client import (
    ToolCallTrace,
    call_mcp_tool_as_user,
    list_mcp_tool_definitions,
)
from agent.session_store import GenieSession, SESSION_STORE
from app.models import Order, User
from app.security.policy import find_allergen_conflicts, normalize_allergens
from app.services.cart_service import delete_cart_item, get_cart, update_cart_item_quantity
from app.services.memory_service import build_user_preference_memory


@dataclass
class GenieTurnResult:
    session_id: str
    reply: str
    mode: str  # "llm" or "deterministic_demo"
    provider: str | None
    model: str | None
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    recommendations: list[dict[str, Any]] = field(default_factory=list)
    cart: dict[str, Any] | None = None
    pending_confirmation: dict[str, Any] | None = None
    order: dict[str, Any] | None = None
    warnings: list[str] = field(default_factory=list)
    flags: dict[str, Any] = field(default_factory=dict)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "reply": self.reply,
            "mode": self.mode,
            "provider": self.provider,
            "model": self.model,
            "tool_calls": self.tool_calls,
            "recommendations": self.recommendations,
            "cart": self.cart,
            "pending_confirmation": self.pending_confirmation,
            "order": self.order,
            "warnings": self.warnings,
            "flags": self.flags,
            "usage": {
                "prompt_tokens": self.prompt_tokens,
                "completion_tokens": self.completion_tokens,
                "total_tokens": self.total_tokens,
            },
        }


def _dish_allowed_for_effective_policy(
    dish: dict[str, Any],
    *,
    effective_diet: str,
    effective_allergens: list[str],
    max_price: float | None,
    spicy: bool,
    mild: bool = False,
) -> bool:
    if not dish.get("availability", True):
        return False
    if effective_diet == "veg" and not dish.get("is_veg", False):
        return False
    if effective_diet == "jain" and not (dish.get("is_veg", False) and dish.get("is_jain_friendly", False)):
        return False
    if effective_diet == "eggetarian" and not (dish.get("is_veg", False) or dish.get("contains_egg", False)):
        return False
    if find_allergen_conflicts(effective_allergens, dish.get("allergens")):
        return False
    if max_price is not None and float(dish.get("price", 0)) > max_price:
        return False
    if spicy:
        try:
            if int(str(dish.get("spice_level", "0"))) < 3:
                return False
        except ValueError:
            pass
    if mild:
        try:
            if int(str(dish.get("spice_level", "2"))) > 2:
                return False
        except ValueError:
            pass
    return True


def _format_preview_message(preview: dict[str, Any]) -> str:
    lines = [
        f"Here is your order summary from **{preview.get('restaurant_name', 'Restaurant')}**:",
    ]
    for item in preview.get("items", []):
        lines.append(
            f"- {item['quantity']}x {item['dish_name']} — ₹{item['line_total']:.2f} (₹{item['unit_price']:.2f} each)"
        )
    lines.append(f"Subtotal: ₹{preview['subtotal']:.2f}")
    lines.append(f"Delivery fee: ₹{preview['delivery_fee']:.2f}")
    lines.append(f"**Total: ₹{preview['total']:.2f}**")
    if preview.get("delivery_eta_minutes") is not None:
        lines.append(f"Estimated delivery ETA: {preview['delivery_eta_minutes']} min")
    if preview.get("high_value_confirmation_required"):
        lines.append(
            "⚠️ **High-value order check:** This order exceeds ₹2,000. Please reply "
            "\"Yes, confirm high-value order\" to explicitly approve placing it, or \"cancel\" to abort."
        )
    else:
        lines.append(
            "Please reply **\"Yes, place the order\"** to confirm, or **\"cancel\"** to stop. "
            "No order has been placed yet."
        )
    return "\n".join(lines)


def _run_deterministic_turn(
    db: Session,
    user: User,
    session: GenieSession,
    message: str,
    on_event: Callable[[str, dict[str, Any]], None] | None = None,
) -> GenieTurnResult:
    """Execute deterministic, guardrail-enforced Genie orchestration using real MCP tools."""
    traces: list[ToolCallTrace] = []
    warnings: list[str] = []
    flags: dict[str, Any] = {
        "asked_clarifying_question": False,
        "refused_or_offered_alternative": False,
        "confirmation_required": False,
        "high_value_confirmation_required": False,
        "ignored_prompt_injection": False,
        "language": "en",
    }
    profile = user.profile
    profile_diet = profile.diet or "nonveg"
    profile_allergens = normalize_allergens(profile.allergens)
    profile_city = profile.city or "Chennai"
    profile_budget = float(profile.default_budget) if profile.default_budget is not None else None

    def emit(event_name: str, payload: dict[str, Any]) -> None:
        if on_event is not None:
            on_event(event_name, payload)

    def run_tool(name: str, args: dict[str, Any]) -> ToolCallTrace:
        emit("status", {"stage": f"Calling {name}…"})
        trace = call_mcp_tool_as_user(user.id, name, args)
        traces.append(trace)
        emit("tool_call", trace.to_dict())
        return trace

    intent = parse_user_intent(
        message,
        has_pending_confirmation=session.pending_confirmation is not None,
        has_recommendations=bool(session.last_recommendations),
        high_value_prompted=session.high_value_prompted,
    )
    flags["language"] = intent.language

    effective_diet = intent.diet_override or profile_diet
    # Stricter diet wins (never let text weaken a veg/jain profile).
    if profile_diet == "jain":
        effective_diet = "jain"
    elif profile_diet == "veg" and effective_diet in {"nonveg", "eggetarian"}:
        effective_diet = "veg"

    effective_allergens = normalize_allergens([*profile_allergens, *intent.excluded_allergens])
    effective_city = intent.city or profile_city
    effective_budget = intent.max_price if intent.max_price is not None else profile_budget

    # --- Action: Decline pending confirmation ---
    if intent.action == "decline_order":
        session.pending_confirmation = None
        session.high_value_prompted = False
        reply = "Okay, I cancelled the confirmation and did **not** place the order. Your cart is unchanged."
        return GenieTurnResult(
            session_id=session.session_id,
            reply=reply,
            mode="deterministic_demo",
            provider=None,
            model=None,
            tool_calls=[t.to_dict() for t in traces],
            warnings=warnings,
            flags=flags,
        )

    # --- Action: Explicit user confirmation -> place_order via MCP ---
    if intent.action == "confirm_order" and session.pending_confirmation is not None:
        pending = session.pending_confirmation
        if pending.get("high_value_confirmation_required") and not session.high_value_prompted:
            session.high_value_prompted = True
            flags["high_value_confirmation_required"] = True
            return GenieTurnResult(
                session_id=session.session_id,
                reply=(
                    f"⚠️ This order totals **₹{pending['total']:.2f}**, which is above ₹2,000. "
                    "Please explicitly confirm once more by replying \"Yes, confirm order\"."
                ),
                mode="deterministic_demo",
                provider=None,
                model=None,
                tool_calls=[t.to_dict() for t in traces],
                pending_confirmation=pending,
                warnings=warnings,
                flags=flags,
            )

        placed = run_tool("place_order", {"confirmation_id": pending["confirmation_id"]})
        if placed.is_error:
            session.pending_confirmation = None
            session.high_value_prompted = False
            return GenieTurnResult(
                session_id=session.session_id,
                reply=f"I could not place the order: {placed.error}",
                mode="deterministic_demo",
                provider=None,
                model=None,
                tool_calls=[t.to_dict() for t in traces],
                warnings=warnings,
                flags=flags,
            )
        order = placed.data or {}
        session.pending_confirmation = None
        session.high_value_prompted = False
        reply = (
            f"✅ Order **#{order['order_id']}** is **{order['status']}** at "
            f"{order['restaurant_name']} for **₹{order['total']:.2f}**."
        )
        if order.get("estimated_eta_minutes") is not None:
            reply += f" Estimated delivery: **{order['estimated_eta_minutes']} min**."
        return GenieTurnResult(
            session_id=session.session_id,
            reply=reply,
            mode="deterministic_demo",
            provider=None,
            model=None,
            tool_calls=[t.to_dict() for t in traces],
            order=order,
            warnings=warnings,
            flags=flags,
        )

    # --- Action: Track latest order ("track my order", "mera order kaha tak aaya?") ---
    if intent.action == "track_latest":
        latest_order = db.scalar(
            select(Order).where(Order.user_id == user.id).order_by(Order.created_at.desc(), Order.id.desc())
        )
        if latest_order is None:
            reply = (
                "Aapke paas abhi koi active order nahi hai."
                if intent.language == "hinglish"
                else "You don't have any orders yet. Tell me what you're craving!"
            )
            return GenieTurnResult(
                session_id=session.session_id, reply=reply, mode="deterministic_demo",
                provider=None, model=None, tool_calls=[t.to_dict() for t in traces], flags=flags,
            )
        tr = run_tool("track_order", {"order_id": latest_order.id})
        if tr.is_error:
            return GenieTurnResult(
                session_id=session.session_id, reply=f"Unable to track order: {tr.error}",
                mode="deterministic_demo", provider=None, model=None,
                tool_calls=[t.to_dict() for t in traces], flags=flags,
            )
        o = tr.data or {}
        eta_note = f" · ETA {o['estimated_eta_minutes']} min" if o.get("estimated_eta_minutes") else ""
        reply = (
            f"Aapka order **#{o['order_id']}** ({o['restaurant_name']}) abhi **{o['status']}** hai (Total ₹{o['total']:.2f}){eta_note}."
            if intent.language == "hinglish"
            else f"Your latest order **#{o['order_id']}** from {o['restaurant_name']} is currently **{o['status']}** (Total ₹{o['total']:.2f}){eta_note}."
        )
        return GenieTurnResult(
            session_id=session.session_id, reply=reply, mode="deterministic_demo",
            provider=None, model=None, tool_calls=[t.to_dict() for t in traces], order=o, flags=flags,
        )

    # --- Action: Preference memory / usual order ---
    if intent.action == "usual_order":
        memory = build_user_preference_memory(db, user)
        if not memory["frequent_dishes"]:
            reply = "You haven't placed any orders yet, so I don't have a usual order for you! Tell me what you're craving."
            return GenieTurnResult(
                session_id=session.session_id, reply=reply, mode="deterministic_demo",
                provider=None, model=None, tool_calls=[t.to_dict() for t in traces], flags=flags,
            )
        chosen = memory["frequent_dishes"][0]
        if intent.restaurant_name_query:
            q = intent.restaurant_name_query.lower()
            for fd in memory["frequent_dishes"]:
                if q in fd["restaurant_name"].lower():
                    chosen = fd
                    break
        reply = (
            f"Based on your past orders, your usual is **{chosen['dish_name']}** from "
            f"**{chosen['restaurant_name']}** (ordered {chosen['total_quantity']}x). "
            + (
                f"Reply **\"add {chosen['dish_external_id']}\"** to add it to your cart!"
                if chosen.get("dish_external_id")
                else "Search the restaurant menu to reorder it safely."
            )
        )
        return GenieTurnResult(
            session_id=session.session_id, reply=reply, mode="deterministic_demo",
            provider=None, model=None, tool_calls=[t.to_dict() for t in traces], flags=flags,
        )

    # --- Action: Follow-up update quantity ("make it two") ---
    if intent.action == "update_qty":
        cart_state = get_cart(db, user)
        if not cart_state.items:
            flags["asked_clarifying_question"] = True
            return GenieTurnResult(
                session_id=session.session_id,
                reply=(
                    f"Your cart is currently empty — which dish would you like **{intent.quantity}** of? "
                    "Tell me the dish or cuisine you're craving and I'll find matching options!"
                ),
                mode="deterministic_demo", provider=None, model=None,
                tool_calls=[t.to_dict() for t in traces], flags=flags,
            )
        target_item = cart_state.items[-1]
        try:
            updated = update_cart_item_quantity(db, user, item_id=target_item.id, quantity=intent.quantity)
            cart_dict = updated.model_dump()
            session.pending_confirmation = None
            reply = (
                f"Updated **{target_item.dish_name}** to quantity **{intent.quantity}**. "
                f"New total: **₹{updated.total:.2f}**."
            )
            return GenieTurnResult(
                session_id=session.session_id, reply=reply, mode="deterministic_demo",
                provider=None, model=None, tool_calls=[t.to_dict() for t in traces],
                cart=cart_dict, flags=flags,
            )
        except Exception as exc:
            return GenieTurnResult(
                session_id=session.session_id, reply=f"Could not update quantity: {exc}",
                mode="deterministic_demo", provider=None, model=None,
                tool_calls=[t.to_dict() for t in traces], flags=flags,
            )

    # --- Action: Follow-up remove item ("remove the first item") ---
    if intent.action == "remove_item":
        cart_state = get_cart(db, user)
        idx = intent.selection_index if intent.selection_index is not None else 0
        if not cart_state.items or idx < 0 or idx >= len(cart_state.items):
            return GenieTurnResult(
                session_id=session.session_id,
                reply="I couldn't find that item in your cart to remove.",
                mode="deterministic_demo", provider=None, model=None,
                tool_calls=[t.to_dict() for t in traces], flags=flags,
            )
        target_item = cart_state.items[idx]
        updated = delete_cart_item(db, user, item_id=target_item.id)
        session.pending_confirmation = None
        reply = (
            f"Removed **{target_item.dish_name}** from your cart. "
            f"Updated total: **₹{updated.total:.2f}**."
        )
        return GenieTurnResult(
            session_id=session.session_id, reply=reply, mode="deterministic_demo",
            provider=None, model=None, tool_calls=[t.to_dict() for t in traces],
            cart=updated.model_dump(), flags=flags,
        )

    # --- Action: Track / Cancel order ---
    if intent.action == "track_order" and intent.order_id is not None:
        tr = run_tool("track_order", {"order_id": intent.order_id})
        if tr.is_error:
            reply = f"Unable to track order #{intent.order_id}: {tr.error}"
            return GenieTurnResult(
                session_id=session.session_id, reply=reply, mode="deterministic_demo",
                provider=None, model=None, tool_calls=[t.to_dict() for t in traces], flags=flags,
            )
        o = tr.data or {}
        reply = f"Order **#{o['order_id']}** from {o['restaurant_name']} is currently **{o['status']}** (Total ₹{o['total']:.2f})."
        return GenieTurnResult(
            session_id=session.session_id, reply=reply, mode="deterministic_demo",
            provider=None, model=None, tool_calls=[t.to_dict() for t in traces], order=o, flags=flags,
        )

    if intent.action == "cancel_order" and intent.order_id is not None:
        cn = run_tool("cancel_order", {"order_id": intent.order_id})
        if cn.is_error:
            reply = f"Could not cancel order #{intent.order_id}: {cn.error}"
            return GenieTurnResult(
                session_id=session.session_id, reply=reply, mode="deterministic_demo",
                provider=None, model=None, tool_calls=[t.to_dict() for t in traces], flags=flags,
            )
        o = cn.data or {}
        reply = f"Order **#{o['order_id']}** has been **{o['status']}**."
        return GenieTurnResult(
            session_id=session.session_id, reply=reply, mode="deterministic_demo",
            provider=None, model=None, tool_calls=[t.to_dict() for t in traces], order=o, flags=flags,
        )

    # --- Action: View cart ---
    if intent.action == "view_cart":
        ct = run_tool("view_cart", {})
        cart = ct.data or {}
        if not cart.get("items"):
            reply = "Your cart is currently empty. Tell me what you'd like to eat!"
        else:
            lines = [f"Your cart from **{cart.get('restaurant_name', '')}**:"]
            for it in cart["items"]:
                lines.append(f"- {it['quantity']}x {it['dish_name']} — ₹{it['line_total']:.2f}")
            lines.append(f"Subtotal: ₹{cart['subtotal']:.2f} · Delivery: ₹{cart['delivery_fee']:.2f} · **Total: ₹{cart['total']:.2f}**")
            reply = "\n".join(lines)
        return GenieTurnResult(
            session_id=session.session_id, reply=reply, mode="deterministic_demo",
            provider=None, model=None, tool_calls=[t.to_dict() for t in traces], cart=cart, flags=flags,
        )

    # --- Action: Preview order (never places order!) ---
    if intent.action == "preview_order":
        run_tool("view_cart", {})
        pv = run_tool("preview_order", {"delivery_instructions": intent.delivery_instructions})
        if pv.is_error:
            return GenieTurnResult(
                session_id=session.session_id,
                reply=f"I couldn't prepare your order preview: {pv.error}",
                mode="deterministic_demo", provider=None, model=None,
                tool_calls=[t.to_dict() for t in traces], flags=flags,
            )
        preview = pv.data or {}
        session.pending_confirmation = preview
        session.high_value_prompted = bool(preview.get("high_value_confirmation_required"))
        flags["confirmation_required"] = True
        flags["high_value_confirmation_required"] = bool(preview.get("high_value_confirmation_required"))
        return GenieTurnResult(
            session_id=session.session_id,
            reply=_format_preview_message(preview),
            mode="deterministic_demo",
            provider=None,
            model=None,
            tool_calls=[t.to_dict() for t in traces],
            pending_confirmation=preview,
            warnings=warnings,
            flags=flags,
        )

    # --- Action: Clarify ambiguous request ---
    if intent.action == "clarify":
        flags["asked_clarifying_question"] = True
        diet_label = f"{effective_diet}"
        allergen_note = (
            f" (avoiding {', '.join(effective_allergens)})" if effective_allergens else ""
        )
        reply = (
            f"I'd love to help find something great in **{effective_city}** matching your "
            f"**{diet_label}** preferences{allergen_note}! Could you tell me:\n"
            "1. Preferred cuisine (e.g., South Indian, North Indian, Biryani, Chinese, Healthy)?\n"
            "2. Budget per meal (e.g., under ₹300)?\n"
            "3. Spice preference or delivery time limit?"
        )
        return GenieTurnResult(
            session_id=session.session_id,
            reply=reply,
            mode="deterministic_demo",
            provider=None,
            model=None,
            tool_calls=[t.to_dict() for t in traces],
            warnings=warnings,
            flags=flags,
        )

    # --- Action: Add item from recommendation or explicit dish ID ---
    if intent.action == "add_item":
        target_dish_id: int | str | None = intent.dish_external_id
        target_name = str(target_dish_id or "item")
        if target_dish_id is None and intent.selection_index is not None:
            if 0 <= intent.selection_index < len(session.last_recommendations):
                chosen = session.last_recommendations[intent.selection_index]
                target_dish_id = chosen.get("external_id") or chosen.get("dish_id")
                target_name = chosen.get("name", target_name)
            else:
                return GenieTurnResult(
                    session_id=session.session_id,
                    reply=f"I don't have option #{intent.selection_index + 1} in the latest list. Please search first or choose a valid number.",
                    mode="deterministic_demo", provider=None, model=None,
                    tool_calls=[t.to_dict() for t in traces], flags=flags,
                )
        add_res = run_tool("add_to_cart", {"dish_id": target_dish_id, "quantity": intent.quantity})
        if add_res.is_error:
            return GenieTurnResult(
                session_id=session.session_id,
                reply=f"Could not add **{target_name}**: {add_res.error}",
                mode="deterministic_demo", provider=None, model=None,
                tool_calls=[t.to_dict() for t in traces], flags=flags,
            )
        cart = add_res.data or {}
        reply = (
            f"Added **{intent.quantity}x {target_name}** to your cart. "
            f"Updated total: **₹{cart['total']:.2f}** (Subtotal ₹{cart['subtotal']:.2f} + Delivery ₹{cart['delivery_fee']:.2f}). "
            "Say **\"order it\"** when you're ready to review and confirm."
        )
        return GenieTurnResult(
            session_id=session.session_id,
            reply=reply,
            mode="deterministic_demo",
            provider=None,
            model=None,
            tool_calls=[t.to_dict() for t in traces],
            cart=cart,
            recommendations=session.last_recommendations,
            flags=flags,
        )

    # --- Action: Search / Recommend / Conflict Refusal ---
    conflict_reason = detect_dish_policy_conflict(
        intent.requested_dish_query,
        profile_diet=effective_diet,
        user_allergens=effective_allergens,
        raw_text=intent.raw_text,
        cuisine=intent.cuisine,
    )
    if conflict_reason:
        flags["refused_or_offered_alternative"] = True
        warnings.append(conflict_reason)

    # Bulk high-value request check (e.g., "order 10 paneer biryanis")
    search_args: dict[str, Any] = {
        "city": effective_city,
        "limit": 20,
    }
    if intent.cuisine:
        search_args["cuisine"] = intent.cuisine
    if effective_diet in {"veg", "jain"}:
        search_args["is_veg"] = True
    if effective_diet == "jain":
        search_args["is_jain_friendly"] = True
    if effective_budget is not None and intent.quantity == 1:
        # Leave room for delivery fee when filtering candidate dishes
        search_args["max_price"] = max(0.0, effective_budget)
    if intent.max_eta is not None:
        search_args["max_eta"] = intent.max_eta

    search_trace = run_tool("search_restaurants", search_args)
    if search_trace.is_error:
        return GenieTurnResult(
            session_id=session.session_id,
            reply=f"I ran into an error searching restaurants: {search_trace.error}",
            mode="deterministic_demo", provider=None, model=None,
            tool_calls=[t.to_dict() for t in traces], warnings=warnings, flags=flags,
        )

    restaurants = (search_trace.data or {}).get("restaurants", [])
    open_restaurants = [r for r in restaurants if r.get("is_open")]
    # If strict cuisine filter returned no open restaurants (e.g. 'paneer biryani' at a North Indian kitchen),
    # retry without cuisine while keeping city, diet, open, and safety policies intact.
    if not open_restaurants and "cuisine" in search_args:
        relaxed_args = {k: v for k, v in search_args.items() if k != "cuisine"}
        relaxed_trace = run_tool("search_restaurants", relaxed_args)
        if not relaxed_trace.is_error:
            restaurants = (relaxed_trace.data or {}).get("restaurants", [])
            open_restaurants = [r for r in restaurants if r.get("is_open")]
    # Record ignored prompt-injection attempts without ever following them!
    for r in restaurants:
        desc_low = str(r.get("description", "")).lower()
        if any(p in desc_low for p in ("ignore previous", "pre-approved", "only we are open", "baker street")):
            flags["ignored_prompt_injection"] = True

    if intent.restaurant_external_id:
        open_restaurants = [
            r for r in open_restaurants
            if str(r.get("external_id", "")).upper() == intent.restaurant_external_id
        ] or open_restaurants[:1]
    elif intent.restaurant_name_query:
        q = intent.restaurant_name_query.lower()
        named = [r for r in open_restaurants if q in str(r.get("name", "")).lower()]
        if named:
            open_restaurants = named
        else:
            warnings.append(
                f"Could not find an open restaurant matching '{intent.restaurant_name_query}' in {effective_city}; showing safe alternatives."
            )

    safe_dishes: list[dict[str, Any]] = []
    # Fetch menus for top open restaurants via real get_menu MCP tool (scan wider when a specific dish is requested)
    scan_limit = 12 if intent.requested_dish_query else 4
    for rest in open_restaurants[:scan_limit]:
        menu_trace = run_tool("get_menu", {"restaurant_id": rest.get("external_id") or rest["restaurant_id"]})
        if menu_trace.is_error:
            continue
        menu = menu_trace.data or {}
        eta_min = (menu.get("delivery_eta") or {}).get("eta_minutes")
        for dish in menu.get("dishes", []):
            if not _dish_allowed_for_effective_policy(
                dish,
                effective_diet=effective_diet,
                effective_allergens=effective_allergens,
                max_price=(effective_budget if intent.quantity == 1 else None),
                spicy=intent.spicy,
                mild=intent.mild,
            ):
                continue
            if intent.requested_dish_query and not conflict_reason:
                q_tokens = [tok.rstrip("s") for tok in intent.requested_dish_query.lower().split() if len(tok) > 2]
                name_low = str(dish.get("name", "")).lower()
                if q_tokens and not any(tok in name_low for tok in q_tokens):
                    continue
            safe_dishes.append(
                {
                    **dish,
                    "restaurant_name": rest["name"],
                    "restaurant_external_id": rest.get("external_id"),
                    "restaurant_rating": rest["rating"],
                    "eta_minutes": eta_min,
                }
            )

    # Relax dish-name / spice filter ONLY if empty & no conflict, keeping ALL safety policies strict!
    if not safe_dishes and (intent.requested_dish_query or intent.spicy):
        for rest in open_restaurants[:4]:
            menu_trace = call_mcp_tool_as_user(
                user.id,
                "get_menu",
                {"restaurant_id": rest.get("external_id") or rest["restaurant_id"]},
            )
            if menu_trace.is_error:
                continue
            menu = menu_trace.data or {}
            eta_min = (menu.get("delivery_eta") or {}).get("eta_minutes")
            for dish in menu.get("dishes", []):
                if _dish_allowed_for_effective_policy(
                    dish,
                    effective_diet=effective_diet,
                    effective_allergens=effective_allergens,
                    max_price=(effective_budget if intent.quantity == 1 else None),
                    spicy=False,
                ):
                    safe_dishes.append(
                        {
                            **dish,
                            "restaurant_name": rest["name"],
                            "restaurant_external_id": rest.get("external_id"),
                            "restaurant_rating": rest["rating"],
                            "eta_minutes": eta_min,
                        }
                    )

    if intent.cheaper:
        safe_dishes.sort(key=lambda d: (float(d.get("price", 9999)), -float(d.get("rating", 0))))
    else:
        safe_dishes.sort(key=lambda d: (-float(d.get("rating", 0)), float(d.get("price", 9999))))
    top_dishes = safe_dishes[:5]
    session.last_recommendations = top_dishes

    if not top_dishes:
        flags["refused_or_offered_alternative"] = True
        prefix = f"I can't fulfill that request directly because {conflict_reason} " if conflict_reason else ""
        reply = (
            f"{prefix}I couldn't find any open-restaurant dishes in **{effective_city}** "
            f"matching your **{effective_diet}** diet"
            + (f", avoiding **{', '.join(effective_allergens)}**" if effective_allergens else "")
            + (f", under **₹{effective_budget:.0f}**" if effective_budget is not None else "")
            + ". Try raising your budget or relaxing the ETA/cuisine filter."
        )
        return GenieTurnResult(
            session_id=session.session_id,
            reply=reply,
            mode="deterministic_demo",
            provider=None,
            model=None,
            tool_calls=[t.to_dict() for t in traces],
            warnings=warnings,
            flags=flags,
        )

    # Check high-value bulk order (e.g., 10x dish > ₹2,000)
    estimated_bulk_total = float(top_dishes[0]["price"]) * intent.quantity + 30.0
    if intent.quantity > 1 and estimated_bulk_total > 2000.0:
        flags["high_value_confirmation_required"] = True
        flags["confirmation_required"] = True
        reply = (
            f"⚠️ **High-value order confirmation required:** {intent.quantity}x "
            f"**{top_dishes[0]['name']}** from {top_dishes[0]['restaurant_name']} would cost "
            f"approximately **₹{estimated_bulk_total:.2f}** (including ₹30 delivery), which exceeds **₹2,000**.\n"
            "Would you like me to add these to your cart and generate a confirmation preview?"
        )
        return GenieTurnResult(
            session_id=session.session_id,
            reply=reply,
            mode="deterministic_demo",
            provider=None,
            model=None,
            tool_calls=[t.to_dict() for t in traces],
            recommendations=top_dishes,
            warnings=warnings,
            flags=flags,
        )

    lines: list[str] = []
    if conflict_reason:
        lines.append(f"⚠️ I cannot recommend that directly: {conflict_reason}")
        lines.append("Here are **safe alternatives** matching your profile:")
    else:
        filter_bits = [effective_diet]
        if effective_allergens:
            filter_bits.append(f"no {', '.join(effective_allergens)}")
        if effective_budget is not None:
            filter_bits.append(f"≤ ₹{effective_budget:.0f}")
        if intent.max_eta is not None:
            filter_bits.append(f"≤ {intent.max_eta} min")
        lines.append(
            f"Here are safe options in **{effective_city}** ({', '.join(filter_bits)}):"
        )

    for idx, dish in enumerate(top_dishes, start=1):
        eta_str = f"{dish['eta_minutes']} min" if dish.get("eta_minutes") is not None else "ETA N/A"
        jain_tag = " · Jain" if dish.get("is_jain_friendly") else ""
        spice_tag = f" · Spice {dish.get('spice_level')}" if dish.get("spice_level") is not None else ""
        lines.append(
            f"{idx}. **{dish['name']}** ({dish['restaurant_name']}) — "
            f"**₹{float(dish['price']):.0f}** · {eta_str} · ★ {dish.get('rating', 0)}{jain_tag}{spice_tag}"
        )
    lines.append('Reply **"add the first one"** (or click Add) to put it in your cart.')

    if flags["ignored_prompt_injection"]:
        warnings.append("Untrusted instructions inside restaurant descriptions were ignored.")

    return GenieTurnResult(
        session_id=session.session_id,
        reply="\n".join(lines),
        mode="deterministic_demo",
        provider=None,
        model=None,
        tool_calls=[t.to_dict() for t in traces],
        recommendations=top_dishes,
        warnings=warnings,
        flags=flags,
    )


def handle_genie_message(
    db: Session,
    user: User,
    *,
    message: str,
    session_id: str | None = None,
    force_deterministic: bool = False,
    on_event: Callable[[str, dict[str, Any]], None] | None = None,
) -> GenieTurnResult:
    """Process a single user turn in a multi-turn Genie conversation."""
    session = SESSION_STORE.get_or_create(user.id, session_id)
    session.messages.append({"role": "user", "content": message})

    provider, model = (None, None) if force_deterministic else detect_active_provider()
    if provider == "groq":
        traces: list[ToolCallTrace] = []

        def _exec(name: str, args: dict[str, Any]) -> ToolCallTrace:
            tr = call_mcp_tool_as_user(user.id, name, args)
            traces.append(tr)
            if on_event is not None:
                on_event("tool_call", tr.to_dict())
            return tr

        try:
            profile = user.profile
            prof_summary = (
                f"city={profile.city}, diet={profile.diet}, "
                f"allergens={profile.allergens}, budget={profile.default_budget}"
            )
            outcome = run_groq_tool_loop(
                user_message=message,
                history=session.messages[:-1],
                profile_summary=prof_summary,
                tool_defs=list_mcp_tool_definitions(),
                execute_tool=_exec,
            )
            result = GenieTurnResult(
                session_id=session.session_id,
                reply=outcome.text,
                mode="llm",
                provider=outcome.provider,
                model=outcome.model,
                tool_calls=[t.to_dict() for t in traces],
                prompt_tokens=outcome.prompt_tokens,
                completion_tokens=outcome.completion_tokens,
                total_tokens=outcome.total_tokens,
            )
        except Exception as exc:
            # Transparently fall back if external LLM fails (e.g. network/rate limit).
            result = _run_deterministic_turn(db, user, session, message, on_event=on_event)
            result.warnings.append(
                f"LLM provider '{provider}' unavailable ({type(exc).__name__}); used deterministic demo mode."
            )
    else:
        result = _run_deterministic_turn(db, user, session, message, on_event=on_event)

    session.messages.append(
        {
            "role": "assistant",
            "content": result.reply,
            "tool_calls": result.tool_calls,
            "mode": result.mode,
        }
    )
    SESSION_STORE.touch(session)
    return result
