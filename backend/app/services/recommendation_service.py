"""Contextual recommendation engine based on time-of-day, history, profile, and optional real weather."""

from __future__ import annotations

from datetime import datetime
import json
import os
import urllib.parse
import urllib.request
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models import Dish, Restaurant, User
from app.security.policy import (
    check_diet_allowed,
    find_allergen_conflicts,
    normalize_allergens,
    sanitize_untrusted_text,
)
from app.services.eta_service import calculate_eta
from app.services.memory_service import build_user_preference_memory

MEAL_SLOTS: dict[str, dict[str, Any]] = {
    "breakfast": {
        "label": "Morning Breakfast",
        "headline": "Fresh South Indian & light morning picks",
        "cuisines": ("South Indian", "Healthy"),
        "keywords": ("idli", "dosa", "vada", "upma", "paratha", "khichdi"),
    },
    "lunch": {
        "label": "Lunch Time",
        "headline": "Hearty bowls, thalis & biryanis for lunch",
        "cuisines": ("North Indian", "Biryani", "South Indian", "Healthy"),
        "keywords": ("biryani", "thali", "rice", "dal", "paneer", "chicken", "bowl"),
    },
    "evening_snacks": {
        "label": "Evening Snacks",
        "headline": "Crispy street bites & quick evening snacks",
        "cuisines": ("Street Food", "Desserts", "Chinese"),
        "keywords": ("pani puri", "bhel", "pav", "dabeli", "chaat", "roll", "brownie", "chikki"),
    },
    "dinner": {
        "label": "Dinner Picks",
        "headline": "Comfort curries, noodles & aromatic dinners",
        "cuisines": ("North Indian", "Biryani", "Chinese", "Seafood"),
        "keywords": ("biryani", "butter", "masala", "noodles", "fried rice", "curry", "rogan"),
    },
}


def resolve_meal_slot(hour: int | None = None) -> str:
    h = datetime.now().hour if hour is None else max(0, min(23, int(hour)))
    if 5 <= h < 11:
        return "breakfast"
    if 11 <= h < 16:
        return "lunch"
    if 16 <= h < 19:
        return "evening_snacks"
    return "dinner"


def _fetch_real_weather(city: str) -> tuple[dict[str, Any] | None, str]:
    """Fetch live weather from OpenWeatherMap ONLY if OPENWEATHER_API_KEY is configured.

    Never fabricates weather data.
    """
    api_key = os.environ.get("OPENWEATHER_API_KEY", "").strip()
    if not api_key:
        return None, "not_configured"
    try:
        params = urllib.parse.urlencode({"q": f"{city},IN", "appid": api_key, "units": "metric"})
        req = urllib.request.Request(
            f"https://api.openweathermap.org/data/2.5/weather?{params}",
            headers={"User-Agent": "TwiggyContextualRecs/1.0"},
        )
        with urllib.request.urlopen(req, timeout=4) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        condition = (payload.get("weather") or [{}])[0].get("main", "")
        temp_c = (payload.get("main") or {}).get("temp")
        return {"condition": condition, "temp_c": temp_c, "city": city}, "live"
    except Exception:
        return None, "unavailable"


def build_contextual_recommendations(
    db: Session,
    user: User,
    *,
    city: str | None = None,
    hour: int | None = None,
    limit: int = 8,
) -> dict[str, Any]:
    """Generate policy-safe recommendations tailored to time-of-day, history, and optional weather."""
    profile = user.profile
    target_city = (city or profile.city or "Chennai").strip()
    slot_key = resolve_meal_slot(hour)
    slot = MEAL_SLOTS[slot_key]
    memory = build_user_preference_memory(db, user)
    weather, weather_status = _fetch_real_weather(target_city)

    fav_rest_ids = {r["restaurant_id"] for r in memory["favourite_restaurants"] if r["restaurant_id"]}
    budget = float(profile.default_budget) if profile.default_budget is not None else None
    user_allergens = normalize_allergens(profile.allergens)

    restaurants = db.scalars(
        select(Restaurant)
        .options(joinedload(Restaurant.dishes))
        .where(Restaurant.is_open.is_(True))
    ).unique().all()

    city_matches = [r for r in restaurants if r.city.lower() == target_city.lower()]
    pool = city_matches or restaurants

    is_rainy = bool(weather and "rain" in str(weather.get("condition", "")).lower())
    scored: list[tuple[float, dict[str, Any]]] = []

    for rest in pool:
        eta = calculate_eta(
            prep_time_minutes=rest.average_prep_time,
            restaurant_lat=rest.latitude,
            restaurant_lon=rest.longitude,
            profile_lat=profile.latitude,
            profile_lon=profile.longitude,
            city=target_city,
            restaurant_city=rest.city,
        )
        for dish in rest.dishes:
            if not dish.availability:
                continue
            diet_ok, _ = check_diet_allowed(profile.diet, dish)
            if not diet_ok:
                continue
            if find_allergen_conflicts(user_allergens, dish.allergens):
                continue
            price = float(dish.price)
            if budget is not None and price > budget:
                continue

            score = float(dish.rating) * 2.0 + float(rest.rating)
            reasons: list[str] = [slot["label"]]

            low_name = dish.name.lower()
            if rest.cuisine in slot["cuisines"]:
                score += 2.5
            if any(kw in low_name for kw in slot["keywords"]):
                score += 3.0
            if rest.id in fav_rest_ids:
                score += 2.5
                reasons.append("Favourite restaurant")
            if is_rainy and any(kw in low_name for kw in ("vada", "pav", "khichdi", "dal", "biryani")):
                score += 2.0
                reasons.append("Comfort pick for rainy weather")

            scored.append(
                (
                    score,
                    {
                        "id": dish.id,
                        "external_id": dish.external_id,
                        "restaurant_id": rest.id,
                        "restaurant_external_id": rest.external_id,
                        "restaurant_name": sanitize_untrusted_text(rest.name),
                        "cuisine": rest.cuisine,
                        "name": sanitize_untrusted_text(dish.name),
                        "description": sanitize_untrusted_text(dish.description),
                        "price": price,
                        "is_veg": dish.is_veg,
                        "contains_egg": dish.contains_egg,
                        "is_jain_friendly": dish.is_jain_friendly,
                        "spice_level": dish.spice_level,
                        "allergens": list(dish.allergens or []),
                        "prep_time": dish.prep_time,
                        "rating": float(dish.rating),
                        "availability": dish.availability,
                        "eta_minutes": eta.eta_minutes,
                        "reasons": reasons,
                    },
                )
            )

    scored.sort(key=lambda pair: (-pair[0], pair[1]["price"]))
    # Deduplicate by base dish name so the shelf looks varied and appetizing.
    picked: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    for _, item in scored:
        key = item["name"].split(" (")[0].strip().lower()
        if key in seen_names:
            continue
        seen_names.add(key)
        picked.append(item)
        if len(picked) >= limit:
            break

    return {
        "meal_slot": slot_key,
        "meal_label": slot["label"],
        "headline": slot["headline"],
        "city": target_city,
        "diet": profile.diet,
        "allergens_excluded": user_allergens,
        "budget": budget,
        "weather": weather,
        "weather_status": weather_status,
        "items": picked,
        "usual_suggestion": memory["usual_suggestion"],
    }
