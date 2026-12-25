"""Automated tests for Twiggy Phase 3 MCP server, confirmation security, and auth."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import threading

import anyio
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models import Order, OrderConfirmation, Restaurant, User
from app.security.jwt_auth import create_access_token
from app.services.confirmation_service import (
    confirm_and_place_order,
    create_order_preview,
    hash_confirmation_token,
)
from mcp_server import create_mcp_server
from mcp_server.context import (
    bind_authenticated_user_id,
    reset_authenticated_user_id,
    set_session_factory_override,
)

EXPECTED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


def _eval_token(
    client: TestClient,
    *,
    diet: str = "veg",
    allergens: list[str] | None = None,
    city: str = "Chennai",
    budget: float = 500.0,
) -> str:
    resp = client.post(
        "/api/eval/token",
        json={
            "diet": diet,
            "allergens": allergens or [],
            "city": city,
            "budget": budget,
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["token"]


def _get_user_by_token(client: TestClient, db: Session, token: str) -> User:
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200, me.text
    user_id = me.json()["id"]
    user = db.scalar(
        select(User).options(joinedload(User.profile)).where(User.id == user_id)
    )
    assert user is not None
    return user


def _call_mcp_tool(mcp, user_id: int, tool_name: str, arguments: dict):
    """Execute a registered MCP tool with verified user context bound."""

    async def _run():
        ctx_tok = bind_authenticated_user_id(user_id)
        try:
            return await mcp.call_tool(tool_name, arguments)
        finally:
            reset_authenticated_user_id(ctx_tok)

    return anyio.run(_run)


def _assert_tool_rejected(mcp, user_id: int, tool_name: str, arguments: dict) -> str:
    """Assert that an MCP tool call fails cleanly (either isError or raised ValueError)."""
    try:
        res = _call_mcp_tool(mcp, user_id, tool_name, arguments)
    except Exception as exc:
        assert str(exc)
        return str(exc)
    is_err = getattr(res, "is_error", getattr(res, "isError", False))
    assert is_err is True, f"Expected tool '{tool_name}' to reject {arguments}, got {res!r}"
    return str(res)


def _extract_payload(tool_result) -> dict:
    """Normalize MCP 2.x CallToolResult into a Python dictionary."""
    if hasattr(tool_result, "structured_content") and tool_result.structured_content is not None:
        return dict(tool_result.structured_content)
    if isinstance(tool_result, tuple) and len(tool_result) == 2 and isinstance(tool_result[1], dict):
        return dict(tool_result[1])
    if hasattr(tool_result, "content") and tool_result.content:
        return json.loads(tool_result.content[0].text)
    if isinstance(tool_result, list) and tool_result:
        return json.loads(tool_result[0].text)
    raise AssertionError(f"Unexpected MCP tool result format: {tool_result!r}")


def test_all_eight_tools_registered_and_schemas_expose_no_user_id() -> None:
    mcp = create_mcp_server()
    tools = anyio.run(mcp.list_tools)
    tool_map = {tool.name: tool for tool in tools}
    assert set(tool_map.keys()) == EXPECTED_TOOLS

    # None of the tools may accept user_id or confirmed boolean bypasses.
    for name, tool in tool_map.items():
        schema = tool.input_schema if hasattr(tool, "input_schema") else tool.inputSchema
        props = schema.get("properties", {})
        assert "user_id" not in props, f"Tool '{name}' must not accept user_id"
        assert "confirmed" not in props, f"Tool '{name}' must not accept confirmed boolean"

    place_schema = (
        tool_map["place_order"].input_schema
        if hasattr(tool_map["place_order"], "input_schema")
        else tool_map["place_order"].inputSchema
    )
    assert "confirmation_id" in place_schema.get("required", [])


def test_mcp_http_auth_rejections(client: TestClient) -> None:
    init_body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "pytest-client", "version": "1.0.0"},
        },
    }

    # Missing token -> 401
    r_missing = client.post("/mcp", json=init_body)
    assert r_missing.status_code == 401
    assert "bearer" in r_missing.headers.get("www-authenticate", "").lower()

    # Invalid token -> 401
    r_invalid = client.post(
        "/mcp",
        json=init_body,
        headers={"Authorization": "Bearer not-a-valid-jwt"},
    )
    assert r_invalid.status_code == 401

    # Expired token -> 401
    expired = create_access_token(
        user_id=1,
        email="expired@example.com",
        expires_minutes=-5,
    )
    r_expired = client.post(
        "/mcp",
        json=init_body,
        headers={"Authorization": f"Bearer {expired}"},
    )
    assert r_expired.status_code == 401


def test_mcp_full_commerce_and_confirmation_flow(
    client: TestClient,
    db: Session,
    db_session_factory,
    catalog: dict,
) -> None:
    token_a = _eval_token(client, diet="veg", allergens=["peanuts"], city="Chennai", budget=500)
    token_b = _eval_token(client, diet="nonveg", allergens=[], city="Chennai", budget=800)
    user_a = _get_user_by_token(client, db, token_a)
    user_b = _get_user_by_token(client, db, token_b)

    mcp = create_mcp_server()
    set_session_factory_override(db_session_factory)
    try:
        # 1. search_restaurants
        search_res = _extract_payload(
            _call_mcp_tool(
                mcp,
                user_a.id,
                "search_restaurants",
                {"city": "Chennai", "is_jain_friendly": True},
            )
        )
        assert search_res["total"] == 1
        rest = search_res["restaurants"][0]
        assert rest["name"] == "Green Leaf Kitchen"
        assert rest["delivery_eta"]["eta_minutes"] is not None
        assert rest["matching_dishes"]

        # 2. get_menu (hides unavailable dish)
        menu_res = _extract_payload(
            _call_mcp_tool(mcp, user_a.id, "get_menu", {"restaurant_id": rest["restaurant_id"]})
        )
        dish_names = [d["name"] for d in menu_res["dishes"]]
        assert "Jain Idli Platter" in dish_names
        assert "Sold Out Pongal" not in dish_names

        # 3. Allergen violation rejected (ignores untrusted description)
        peanut_dish = catalog["peanut_veg_dish"]
        peanut_err = _assert_tool_rejected(
            mcp,
            user_a.id,
            "add_to_cart",
            {"dish_id": peanut_dish.id, "quantity": 1},
        )
        assert "peanut" in peanut_err.lower()

        # 4. Closed restaurant rejected
        closed_err = _assert_tool_rejected(
            mcp,
            user_a.id,
            "add_to_cart",
            {"dish_id": catalog["closed_rest_dish"].id, "quantity": 1},
        )
        assert "closed" in closed_err.lower()

        # 5. add_to_cart valid dish
        jain_dish = catalog["jain_dish"]
        cart_res = _extract_payload(
            _call_mcp_tool(mcp, user_a.id, "add_to_cart", {"dish_id": jain_dish.id, "quantity": 2})
        )
        assert cart_res["subtotal"] == 240.0
        assert cart_res["total"] == 270.0

        # 6. view_cart returns authenticated user's cart only
        viewed_a = _extract_payload(_call_mcp_tool(mcp, user_a.id, "view_cart", {}))
        viewed_b = _extract_payload(_call_mcp_tool(mcp, user_b.id, "view_cart", {}))
        assert len(viewed_a["items"]) == 1
        assert viewed_b["items"] == []

        # 7. preview_order generates hashed confirmation token without placing order
        preview = _extract_payload(
            _call_mcp_tool(
                mcp,
                user_a.id,
                "preview_order",
                {"delivery_instructions": "Leave at gate"},
            )
        )
        assert preview["confirmation_required"] is True
        conf_id = preview["confirmation_id"]
        assert conf_id
        # Ensure raw token is NOT stored in DB, only SHA-256 hash.
        stored = db.scalar(
            select(OrderConfirmation).where(
                OrderConfirmation.confirmation_token_hash == hash_confirmation_token(conf_id)
            )
        )
        assert stored is not None
        assert stored.confirmation_token_hash != conf_id
        assert db.scalar(select(func.count(Order.id))) == 0

        # 8. Reject place_order without valid confirmation / literal boolean / wrong user
        for bad_conf in ("", "true", "confirmed", "nonexistent-token-123"):
            _assert_tool_rejected(mcp, user_a.id, "place_order", {"confirmation_id": bad_conf})

        _assert_tool_rejected(
            mcp,
            user_b.id,
            "place_order",
            {"confirmation_id": conf_id},
        )

        # 9. Valid place_order consumes confirmation and creates order
        order = _extract_payload(
            _call_mcp_tool(mcp, user_a.id, "place_order", {"confirmation_id": conf_id})
        )
        assert order["status"] == "PLACED"
        assert order["total"] == preview["total"]
        order_id = order["order_id"]

        # 10. Replay of consumed confirmation rejected
        _assert_tool_rejected(mcp, user_a.id, "place_order", {"confirmation_id": conf_id})

        # 11. track_order works for owner, rejected for User B
        tracked = _extract_payload(_call_mcp_tool(mcp, user_a.id, "track_order", {"order_id": order_id}))
        assert tracked["order_id"] == order_id
        assert tracked["status"] == "PLACED"

        _assert_tool_rejected(mcp, user_b.id, "track_order", {"order_id": order_id})

        # 12. cancel_order rejected for User B, succeeds for owner
        _assert_tool_rejected(mcp, user_b.id, "cancel_order", {"order_id": order_id})

        cancelled = _extract_payload(
            _call_mcp_tool(mcp, user_a.id, "cancel_order", {"order_id": order_id})
        )
        assert cancelled["status"] == "CANCELLED"
    finally:
        set_session_factory_override(None)


def test_confirmation_rejects_expired_and_changed_cart(
    client: TestClient,
    db: Session,
    db_session_factory,
    catalog: dict,
) -> None:
    token = _eval_token(client, diet="veg", allergens=[], city="Chennai", budget=500)
    user = _get_user_by_token(client, db, token)
    jain_dish = catalog["jain_dish"]

    client.post(
        "/api/cart/items",
        headers={"Authorization": f"Bearer {token}"},
        json={"dish_id": jain_dish.id, "quantity": 1},
    )

    # Expired confirmation rejected.
    preview_exp = create_order_preview(db, user)
    row = db.scalar(
        select(OrderConfirmation).where(
            OrderConfirmation.confirmation_token_hash
            == hash_confirmation_token(preview_exp.confirmation_id)
        )
    )
    assert row is not None
    row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=10)
    db.commit()
    try:
        confirm_and_place_order(db, user, confirmation_id=preview_exp.confirmation_id)
        raise AssertionError("Expected expired confirmation rejection.")
    except HTTPException as exc:
        assert exc.status_code == 409

    # Changed cart quantity after preview rejected.
    preview_changed = create_order_preview(db, user)
    client.post(
        "/api/cart/items",
        headers={"Authorization": f"Bearer {token}"},
        json={"dish_id": jain_dish.id, "quantity": 1},
    )
    db.expire_all()
    user_reloaded = _get_user_by_token(client, db, token)
    try:
        confirm_and_place_order(db, user_reloaded, confirmation_id=preview_changed.confirmation_id)
        raise AssertionError("Expected changed cart rejection.")
    except HTTPException as exc:
        assert exc.status_code == 409

    # Price change after preview rejected.
    preview_price = create_order_preview(db, user_reloaded)
    jain_dish.price = Decimal("199.00")
    db.commit()
    try:
        confirm_and_place_order(db, user_reloaded, confirmation_id=preview_price.confirmation_id)
        raise AssertionError("Expected changed price rejection.")
    except HTTPException as exc:
        assert exc.status_code == 409

    # Restaurant closed after preview rejected.
    jain_dish.price = Decimal("120.00")
    db.commit()
    preview_close = create_order_preview(db, user_reloaded)
    rest: Restaurant = catalog["open_veg_rest"]
    rest.is_open = False
    db.commit()
    try:
        confirm_and_place_order(db, user_reloaded, confirmation_id=preview_close.confirmation_id)
        raise AssertionError("Expected closed restaurant rejection.")
    except HTTPException as exc:
        assert exc.status_code == 409


def test_concurrent_duplicate_confirmation_only_places_one_order(
    client: TestClient,
    db: Session,
    db_session_factory,
    catalog: dict,
) -> None:
    token = _eval_token(client, diet="veg", allergens=[], city="Chennai", budget=500)
    user = _get_user_by_token(client, db, token)

    client.post(
        "/api/cart/items",
        headers={"Authorization": f"Bearer {token}"},
        json={"dish_id": catalog["jain_dish"].id, "quantity": 1},
    )
    preview = create_order_preview(db, user)
    conf_id = preview.confirmation_id
    user_id = user.id

    barrier = threading.Barrier(5)

    def _attempt() -> str:
        with db_session_factory() as thread_db:
            thread_user = thread_db.scalar(
                select(User)
                .options(joinedload(User.profile))
                .where(User.id == user_id)
            )
            assert thread_user is not None
            barrier.wait()
            try:
                order = confirm_and_place_order(
                    thread_db,
                    thread_user,
                    confirmation_id=conf_id,
                )
                return f"OK:{order.id}"
            except HTTPException as exc:
                return f"ERR:{exc.status_code}"

    with ThreadPoolExecutor(max_workers=5) as pool:
        outcomes = list(pool.map(lambda _: _attempt(), range(5)))

    successes = [o for o in outcomes if o.startswith("OK:")]
    failures = [o for o in outcomes if o.startswith("ERR:")]
    assert len(successes) == 1, outcomes
    assert len(failures) == 4, outcomes

    with db_session_factory() as verify_db:
        assert verify_db.scalar(select(func.count(Order.id))) == 1
