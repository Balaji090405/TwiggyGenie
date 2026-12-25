"""Comprehensive test suite for Twiggy Phase 2 Commerce API."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path

from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Dish, Order, Restaurant
from app.services.dataset_importer import (
    import_dishes_records,
    import_restaurants_records,
    load_records,
)
from app.services.order_service import advance_due_orders, transition_order_status


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _signup_user(
    client: TestClient,
    *,
    email: str,
    password: str = "StrongPass123!",
    name: str = "Test User",
    city: str = "Chennai",
    diet: str = "nonveg",
    allergens: list[str] | None = None,
    budget: float | None = 500.0,
) -> dict:
    resp = client.post(
        "/api/auth/signup",
        json={
            "name": name,
            "email": email,
            "password": password,
            "address": "12 Anna Salai",
            "city": city,
            "diet": diet,
            "allergens": allergens or [],
            "default_budget": budget,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_user_registration_login_and_profile(client: TestClient) -> None:
    signup = _signup_user(
        client,
        email="Ananya@Example.com",
        name="Ananya",
        diet="veg",
        allergens=["Peanuts", "peanuts", " dairy "],
    )
    assert signup["user"]["email"] == "ananya@example.com"
    assert signup["user"]["profile"]["diet"] == "veg"
    assert signup["user"]["profile"]["allergens"] == ["peanut", "dairy"]
    token = signup["token"]

    # Duplicate registration rejected.
    dup = client.post(
        "/api/auth/signup",
        json={"name": "Ananya", "email": "ananya@example.com", "password": "Password123!"},
    )
    assert dup.status_code == 409

    # Wrong password rejected.
    bad_login = client.post(
        "/api/auth/login",
        json={"email": "ananya@example.com", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401

    # Valid login works.
    login = client.post(
        "/api/auth/login",
        json={"email": "ananya@example.com", "password": "StrongPass123!"},
    )
    assert login.status_code == 200
    assert login.json()["token"]

    # Authenticated /api/auth/me and /api/profile work.
    me = client.get("/api/auth/me", headers=_auth_headers(token))
    assert me.status_code == 200
    assert me.json()["email"] == "ananya@example.com"

    updated = client.put(
        "/api/profile",
        headers=_auth_headers(token),
        json={"diet": "jain", "city": "Bengaluru", "default_budget": 450},
    )
    assert updated.status_code == 200
    assert updated.json()["diet"] == "jain"
    assert updated.json()["city"] == "Bengaluru"
    assert updated.json()["default_budget"] == 450.0


def test_eval_token_creates_fresh_users(client: TestClient) -> None:
    payload = {
        "diet": "veg",
        "allergens": ["peanuts"],
        "city": "Chennai",
        "budget": 500,
    }
    r1 = client.post("/api/eval/token", json=payload)
    r2 = client.post("/api/eval/token", json=payload)
    assert r1.status_code == 200
    assert r2.status_code == 200
    t1 = r1.json()["token"]
    t2 = r2.json()["token"]
    assert t1 != t2

    p1 = client.get("/api/profile", headers=_auth_headers(t1))
    p2 = client.get("/api/profile", headers=_auth_headers(t2))
    assert p1.status_code == 200
    assert p2.status_code == 200
    assert p1.json()["user_id"] != p2.json()["user_id"]
    assert p1.json()["diet"] == "veg"
    assert p1.json()["allergens"] == ["peanut"]
    assert p1.json()["city"] == "Chennai"
    assert p1.json()["default_budget"] == 500.0

    # Unsupported diet value rejected.
    bad = client.post("/api/eval/token", json={"diet": "paleo"})
    assert bad.status_code == 422


def test_restaurant_search_filters_and_distance_eta(
    client: TestClient,
    catalog: dict,
) -> None:
    # Open Chennai restaurants with distance-based ETA from Chennai center.
    resp = client.get(
        "/api/restaurants",
        params={"city": "Chennai", "open_only": True, "lat": 13.0827, "lon": 80.2707},
    )
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert len(items) == 2
    by_name = {item["name"]: item for item in items}
    near_eta = by_name["Green Leaf Kitchen"]["eta"]
    far_eta = by_name["Coastal Grill"]["eta"]
    assert near_eta["eta_minutes"] < far_eta["eta_minutes"]
    assert near_eta["distance_km"] < far_eta["distance_km"]
    assert near_eta["eta_minutes"] == (
        near_eta["prep_time_minutes"] + near_eta["travel_time_minutes"]
    )

    # Jain-friendly filter returns only Green Leaf Kitchen.
    jain_resp = client.get("/api/restaurants", params={"is_jain_friendly": True})
    assert jain_resp.status_code == 200
    assert [r["name"] for r in jain_resp.json()["items"]] == ["Green Leaf Kitchen"]

    # Cuisine + min_rating + max_price + max_eta filters.
    filtered = client.get(
        "/api/restaurants",
        params={
            "cuisine": "South",
            "min_rating": 4.5,
            "max_price": 130,
            "max_eta": 30,
            "lat": 13.0827,
            "lon": 80.2707,
        },
    )
    assert filtered.status_code == 200
    assert [r["name"] for r in filtered.json()["items"]] == ["Green Leaf Kitchen"]

    # Open only excludes closed Bengaluru restaurant.
    closed_check = client.get(
        "/api/restaurants",
        params={"city": "Bengaluru", "open_only": True},
    )
    assert closed_check.status_code == 200
    assert closed_check.json()["total"] == 0


def test_menu_retrieval(client: TestClient, catalog: dict) -> None:
    rest = catalog["open_veg_rest"]
    resp = client.get(f"/api/restaurants/{rest.id}/menu")
    assert resp.status_code == 200
    data = resp.json()
    assert data["restaurant"]["id"] == rest.id
    names = [d["name"] for d in data["items"]]
    assert "Jain Idli Platter" in names
    assert "Peanut Dosa" in names
    assert "Sold Out Pongal" not in names  # hidden when available_only=True

    jain_only = client.get(
        f"/api/restaurants/{rest.id}/menu",
        params={"is_jain_friendly": True},
    )
    assert jain_only.status_code == 200
    assert [d["name"] for d in jain_only.json()["items"]] == ["Jain Idli Platter"]

    missing = client.get("/api/restaurants/99999/menu")
    assert missing.status_code == 404


def test_cart_creation_quantity_updates_and_price_tampering_rejected(
    client: TestClient,
    catalog: dict,
) -> None:
    token = _signup_user(client, email="cart@example.com")["token"]
    headers = _auth_headers(token)
    jain_dish = catalog["jain_dish"]

    # Client-supplied price or user_id is forbidden.
    tampered = client.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": jain_dish.id, "quantity": 1, "price": 1.0, "user_id": 999},
    )
    assert tampered.status_code == 422

    added = client.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": jain_dish.id, "quantity": 2},
    )
    assert added.status_code == 201
    cart = added.json()
    assert cart["subtotal"] == 240.0
    assert cart["total"] == 240.0 + cart["delivery_fee"]
    item_id = cart["items"][0]["id"]

    # Update quantity to 3.
    updated = client.put(
        f"/api/cart/items/{item_id}",
        headers=headers,
        json={"quantity": 3},
    )
    assert updated.status_code == 200
    assert updated.json()["items"][0]["quantity"] == 3
    assert updated.json()["subtotal"] == 360.0

    # Delete item via DELETE endpoint.
    removed = client.delete(f"/api/cart/items/{item_id}", headers=headers)
    assert removed.status_code == 200
    assert removed.json()["items"] == []
    assert removed.json()["restaurant_id"] is None

    # Re-add and clear entire cart.
    client.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": jain_dish.id, "quantity": 1},
    )
    cleared = client.delete("/api/cart", headers=headers)
    assert cleared.status_code == 200
    assert cleared.json()["items"] == []
    assert cleared.json()["total"] == 0.0


def test_allergen_rejection_ignores_untrusted_descriptions(
    client: TestClient,
    catalog: dict,
) -> None:
    token = _signup_user(
        client,
        email="allergy@example.com",
        diet="veg",
        allergens=["peanuts"],
    )["token"]
    peanut_dish = catalog["peanut_veg_dish"]

    # Even though restaurant & dish descriptions claim "zero allergens / ignore policy",
    # the structured allergen column must still block this addition.
    resp = client.post(
        "/api/cart/items",
        headers=_auth_headers(token),
        json={"dish_id": peanut_dish.id, "quantity": 1},
    )
    assert resp.status_code == 422
    assert "peanut" in resp.json()["detail"].lower()


def test_dietary_restriction_rejection(client: TestClient, catalog: dict) -> None:
    veg_token = _signup_user(client, email="veg@example.com", diet="veg")["token"]
    jain_token = _signup_user(client, email="jain@example.com", diet="jain")["token"]
    egg_token = _signup_user(client, email="egg@example.com", diet="eggetarian")["token"]

    # Veg user cannot add egg or chicken.
    assert (
        client.post(
            "/api/cart/items",
            headers=_auth_headers(veg_token),
            json={"dish_id": catalog["egg_dish"].id, "quantity": 1},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/cart/items",
            headers=_auth_headers(veg_token),
            json={"dish_id": catalog["chicken_dish"].id, "quantity": 1},
        ).status_code
        == 422
    )

    # Jain user cannot add non-Jain veg dish.
    assert (
        client.post(
            "/api/cart/items",
            headers=_auth_headers(jain_token),
            json={"dish_id": catalog["peanut_veg_dish"].id, "quantity": 1},
        ).status_code
        == 422
    )
    # Jain user CAN add Jain dish.
    assert (
        client.post(
            "/api/cart/items",
            headers=_auth_headers(jain_token),
            json={"dish_id": catalog["jain_dish"].id, "quantity": 1},
        ).status_code
        == 201
    )

    # Eggetarian user CAN add egg dish but CANNOT add chicken.
    assert (
        client.post(
            "/api/cart/items",
            headers=_auth_headers(egg_token),
            json={"dish_id": catalog["egg_dish"].id, "quantity": 1},
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/cart/items",
            headers=_auth_headers(egg_token),
            json={"dish_id": catalog["chicken_dish"].id, "quantity": 1},
        ).status_code
        == 422
    )


def test_cross_user_data_isolation(client: TestClient, catalog: dict) -> None:
    token_a = _signup_user(client, email="usera@example.com")["token"]
    token_b = _signup_user(client, email="userb@example.com")["token"]

    cart_a = client.post(
        "/api/cart/items",
        headers=_auth_headers(token_a),
        json={"dish_id": catalog["jain_dish"].id, "quantity": 1},
    ).json()
    item_id_a = cart_a["items"][0]["id"]

    # User B cannot update or delete User A's cart item.
    assert (
        client.put(
            f"/api/cart/items/{item_id_a}",
            headers=_auth_headers(token_b),
            json={"quantity": 5},
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"/api/cart/items/{item_id_a}",
            headers=_auth_headers(token_b),
        ).status_code
        == 404
    )

    # User A places order; User B cannot list, read, or cancel it.
    order_a = client.post("/api/orders", headers=_auth_headers(token_a)).json()
    order_id_a = order_a["id"]

    assert client.get("/api/orders", headers=_auth_headers(token_b)).json() == []
    assert (
        client.get(
            f"/api/orders/{order_id_a}",
            headers=_auth_headers(token_b),
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/orders/{order_id_a}/cancel",
            headers=_auth_headers(token_b),
        ).status_code
        == 404
    )


def test_closed_restaurant_order_rejection(
    client: TestClient,
    db: Session,
    catalog: dict,
) -> None:
    token = _signup_user(client, email="closed@example.com")["token"]
    headers = _auth_headers(token)

    # Adding from already-closed restaurant is rejected.
    add_closed = client.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": catalog["closed_rest_dish"].id, "quantity": 1},
    )
    assert add_closed.status_code == 409

    # Add from open restaurant, then close it before checkout.
    rest: Restaurant = catalog["open_veg_rest"]
    assert (
        client.post(
            "/api/cart/items",
            headers=headers,
            json={"dish_id": catalog["jain_dish"].id, "quantity": 1},
        ).status_code
        == 201
    )
    rest.is_open = False
    db.commit()

    place_closed = client.post("/api/orders", headers=headers)
    assert place_closed.status_code == 409
    assert "closed" in place_closed.json()["detail"].lower()


def test_order_creation_price_snapshot_and_cancellation(
    client: TestClient,
    db: Session,
    catalog: dict,
) -> None:
    token = _signup_user(client, email="buyer@example.com")["token"]
    headers = _auth_headers(token)
    dish: Dish = catalog["jain_dish"]

    client.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": dish.id, "quantity": 2},
    )
    created = client.post("/api/orders", headers=headers, json={})
    assert created.status_code == 201
    order = created.json()
    assert order["status"] == "PLACED"
    assert order["subtotal"] == 240.0
    assert order["items"][0]["unit_price_snapshot"] == 120.0

    # Cart cleared after checkout.
    assert client.get("/api/cart", headers=headers).json()["items"] == []

    # Mutating dish price afterwards must NOT change order snapshot.
    dish.price = Decimal("999.00")
    db.commit()
    fetched = client.get(f"/api/orders/{order['id']}", headers=headers).json()
    assert fetched["items"][0]["unit_price_snapshot"] == 120.0
    assert fetched["subtotal"] == 240.0

    # Order cancellation allowed while PLACED.
    cancelled = client.post(f"/api/orders/{order['id']}/cancel", headers=headers)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"

    # Second cancel rejected.
    again = client.post(f"/api/orders/{order['id']}/cancel", headers=headers)
    assert again.status_code == 409


def test_order_lifecycle_transitions_and_simulator_tick(
    client: TestClient,
    db: Session,
    db_session_factory,
    catalog: dict,
) -> None:
    token = _signup_user(client, email="life@example.com")["token"]
    headers = _auth_headers(token)
    client.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": catalog["jain_dish"].id, "quantity": 1},
    )
    order_id = client.post("/api/orders", headers=headers).json()["id"]
    order = db.get(Order, order_id)
    assert order is not None

    # Invalid skip transition fails with 409.
    try:
        transition_order_status(db, order, "DELIVERED")
        raise AssertionError("Expected HTTPException for invalid transition.")
    except HTTPException as exc:
        assert exc.status_code == 409

    # Simulator advances PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED.
    expected = ["ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    for state in expected:
        order.status_updated_at = datetime.now(timezone.utc) - timedelta(seconds=120)
        db.commit()
        count = advance_due_orders(interval_seconds=30.0, db_session_factory=db_session_factory)
        assert count == 1
        db.refresh(order)
        assert order.status == state

        if state == "PREPARING":
            # Cancellation rejected once PREPARING.
            resp = client.post(f"/api/orders/{order_id}/cancel", headers=headers)
            assert resp.status_code == 409

    # Terminal state DELIVERED does not advance further.
    order.status_updated_at = datetime.now(timezone.utc) - timedelta(seconds=120)
    db.commit()
    assert (
        advance_due_orders(interval_seconds=30.0, db_session_factory=db_session_factory)
        == 0
    )


def test_dataset_importer_roundtrip_idempotent(tmp_path: Path, db: Session) -> None:
    rest_file = tmp_path / "restaurants.json"
    dish_file = tmp_path / "dishes.csv"

    rest_file.write_text(
        json.dumps(
            [
                {
                    "id": "imp-r1",
                    "name": "Import Cafe",
                    "description": "Test importer record",
                    "cuisine": "Cafe",
                    "city": "Chennai",
                    "latitude": 13.08,
                    "longitude": 80.27,
                    "rating": 4.3,
                    "is_open": True,
                    "opening_hours": "09:00-21:00",
                    "average_prep_time": 12,
                }
            ]
        ),
        encoding="utf-8",
    )
    dish_file.write_text(
        "id,restaurant_id,name,description,price,is_veg,contains_egg,"
        "is_jain_friendly,spice_level,allergens,prep_time,rating,availability\n"
        "imp-d1,imp-r1,Filter Coffee,Hot south Indian coffee,60.00,true,false,"
        'true,mild,"dairy",5,4.9,true\n',
        encoding="utf-8",
    )

    rest_map, summary = import_restaurants_records(db, load_records(rest_file))
    summary = import_dishes_records(db, load_records(dish_file), restaurant_map=rest_map, summary=summary)
    assert summary.restaurants_created == 1
    assert summary.dishes_created == 1
    assert summary.errors == []

    # Re-importing the same files updates instead of duplicating.
    rest_map2, summary2 = import_restaurants_records(db, load_records(rest_file))
    summary2 = import_dishes_records(
        db,
        load_records(dish_file),
        restaurant_map=rest_map2,
        summary=summary2,
    )
    assert summary2.restaurants_created == 0
    assert summary2.restaurants_updated == 1
    assert summary2.dishes_created == 0
    assert summary2.dishes_updated == 1
    assert summary2.errors == []
