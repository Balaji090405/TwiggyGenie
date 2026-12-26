"""Modular, idempotent JSON/CSV dataset importer supporting generic and twiggy_genie_v1 schemas.

Supports importing supplied datasets without modifying source files or
fabricating missing records.
"""

import csv
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Dish, Restaurant
from app.security.policy import normalize_allergens, sanitize_untrusted_text

TARGET_RESTAURANT_COUNT = 120
TARGET_DISH_COUNT = 3000
TARGET_INTENT_COUNT = 40


@dataclass
class ImportSummary:
    restaurants_created: int = 0
    restaurants_updated: int = 0
    dishes_created: int = 0
    dishes_updated: int = 0
    errors: list[str] = field(default_factory=list)


def _parse_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "y", "veg", "open", "available"}:
        return True
    if text in {"0", "false", "no", "n", "nonveg", "closed", "unavailable"}:
        return False
    return default


def _parse_allergens(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return normalize_allergens(value)
    text = str(value).strip()
    if not text:
        return []
    if text.startswith("["):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                return normalize_allergens(parsed)
        except json.JSONDecodeError:
            pass
    return normalize_allergens(text.replace(";", ","))


def _parse_decimal(value: Any, field_name: str) -> Decimal:
    try:
        dec = Decimal(str(value).strip())
    except (InvalidOperation, ValueError, AttributeError) as exc:
        raise ValueError(f"Invalid decimal value for '{field_name}': {value!r}") from exc
    if dec < 0:
        raise ValueError(f"'{field_name}' must be non-negative.")
    return dec.quantize(Decimal("0.01"))


def _parse_float(value: Any, field_name: str, *, min_val: float, max_val: float) -> float:
    try:
        num = float(str(value).strip())
    except (ValueError, TypeError) as exc:
        raise ValueError(f"Invalid float value for '{field_name}': {value!r}") from exc
    if num < min_val or num > max_val:
        raise ValueError(
            f"'{field_name}' must be between {min_val} and {max_val}, got {num}."
        )
    return num


def _parse_int(value: Any, field_name: str, default: int = 0) -> int:
    if value is None or str(value).strip() == "":
        return default
    try:
        num = int(float(str(value).strip()))
    except (ValueError, TypeError) as exc:
        raise ValueError(f"Invalid integer value for '{field_name}': {value!r}") from exc
    if num < 0:
        raise ValueError(f"'{field_name}' must be non-negative.")
    return num


def _first_present(record: dict[str, Any], *keys: str, default: Any = None) -> Any:
    for key in keys:
        if key in record and record[key] is not None and str(record[key]).strip() != "":
            return record[key]
    return default


def load_records(path: Path) -> list[dict[str, Any]]:
    """Load tabular records from a JSON or CSV file without altering the file."""
    suffix = path.suffix.lower()
    if suffix == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            return [dict(row) for row in csv.DictReader(handle)]

    if suffix == ".json":
        with path.open("r", encoding="utf-8") as handle:
            raw = json.load(handle)
        if isinstance(raw, list):
            return raw
        if isinstance(raw, dict):
            for key in ("restaurants", "dishes", "menu", "items", "intents", "data"):
                if isinstance(raw.get(key), list):
                    return raw[key]
        raise ValueError(f"Unsupported JSON structure in {path}")

    raise ValueError(f"Unsupported file format '{suffix}' for {path}. Use JSON or CSV.")


def _extract_external_id(record: dict[str, Any]) -> str | None:
    raw = _first_present(record, "external_id", "id")
    if raw is None:
        return None
    cleaned = str(raw).strip()
    return cleaned or None


def import_restaurants_records(
    db: Session,
    records: list[dict[str, Any]],
    *,
    summary: ImportSummary | None = None,
    dry_run: bool = False,
) -> tuple[dict[str, Restaurant], ImportSummary]:
    """Upsert Restaurant records (supports both generic and twiggy_genie_v1 schemas)."""
    result = summary or ImportSummary()
    rest_map: dict[str, Restaurant] = {}
    embedded_dishes: list[dict[str, Any]] = []

    for idx, rec in enumerate(records, start=1):
        try:
            ext_id = _extract_external_id(rec)
            name = sanitize_untrusted_text(str(rec.get("name", "")))
            cuisine = sanitize_untrusted_text(str(rec.get("cuisine", "")))
            city = sanitize_untrusted_text(str(rec.get("city", "")))
            if not name or not city:
                raise ValueError("Missing required 'name' or 'city'.")

            raw_lat = _first_present(rec, "latitude", "lat")
            raw_lon = _first_present(rec, "longitude", "lng", "lon")
            latitude = _parse_float(raw_lat, "latitude", min_val=-90, max_val=90)
            longitude = _parse_float(raw_lon, "longitude", min_val=-180, max_val=180)
            rating = _parse_float(rec.get("rating", 0.0), "rating", min_val=0, max_val=5)
            is_open = _parse_bool(rec.get("is_open", True), default=True)
            opening_hours = sanitize_untrusted_text(
                str(_first_present(rec, "opening_hours", "open_hours", default=""))
            )
            avg_prep = _parse_int(rec.get("average_prep_time", 20), "average_prep_time", 20)
            description = sanitize_untrusted_text(str(rec.get("description", "")))

            existing: Restaurant | None = None
            if ext_id is not None:
                existing = db.scalar(
                    select(Restaurant).where(Restaurant.external_id == ext_id)
                )
            if existing is None:
                existing = db.scalar(
                    select(Restaurant).where(
                        func.lower(Restaurant.name) == name.lower(),
                        func.lower(Restaurant.city) == city.lower(),
                    )
                )

            if existing is not None:
                existing.name = name
                existing.description = description
                existing.cuisine = cuisine
                existing.city = city
                existing.latitude = latitude
                existing.longitude = longitude
                existing.rating = rating
                existing.is_open = is_open
                existing.opening_hours = opening_hours
                existing.average_prep_time = avg_prep
                if ext_id and not existing.external_id:
                    existing.external_id = ext_id
                target = existing
                result.restaurants_updated += 1
            else:
                target = Restaurant(
                    external_id=ext_id,
                    name=name,
                    description=description,
                    cuisine=cuisine,
                    city=city,
                    latitude=latitude,
                    longitude=longitude,
                    rating=rating,
                    is_open=is_open,
                    opening_hours=opening_hours,
                    average_prep_time=avg_prep,
                )
                db.add(target)
                db.flush()
                result.restaurants_created += 1

            if ext_id is not None:
                rest_map[ext_id] = target
            rest_map[f"{name.lower()}::{city.lower()}"] = target

            if isinstance(rec.get("dishes"), list):
                for dish_rec in rec["dishes"]:
                    if isinstance(dish_rec, dict):
                        copied = dict(dish_rec)
                        copied.setdefault("restaurant_id", ext_id or target.id)
                        embedded_dishes.append(copied)
        except Exception as exc:
            result.errors.append(f"Restaurant row #{idx}: {exc}")

    if embedded_dishes:
        import_dishes_records(
            db,
            embedded_dishes,
            restaurant_map=rest_map,
            summary=result,
            dry_run=dry_run,
        )

    if dry_run:
        db.rollback()
    else:
        db.commit()

    return rest_map, result


def _parse_diet_flags(rec: dict[str, Any]) -> tuple[bool, bool]:
    """Map either veg_type (veg/egg/nonveg) or boolean is_veg/contains_egg fields."""
    raw_veg_type = rec.get("veg_type")
    if raw_veg_type is not None and str(raw_veg_type).strip() != "":
        veg_type = str(raw_veg_type).strip().lower()
        if veg_type == "veg":
            return True, False
        if veg_type in {"egg", "eggetarian"}:
            return False, True
        if veg_type == "nonveg":
            return False, False
        raise ValueError(f"Unsupported veg_type '{raw_veg_type}'.")

    is_veg = _parse_bool(rec.get("is_veg", True), default=True)
    contains_egg = _parse_bool(rec.get("contains_egg", False), default=False)
    return is_veg, contains_egg


def _refresh_restaurant_average_prep_times(db: Session) -> None:
    """Derive each restaurant's average_prep_time from its imported dishes."""
    rows = db.execute(
        select(Dish.restaurant_id, func.avg(Dish.prep_time)).group_by(Dish.restaurant_id)
    ).all()
    for rest_id, avg_prep in rows:
        if avg_prep is not None:
            restaurant = db.get(Restaurant, rest_id)
            if restaurant is not None:
                restaurant.average_prep_time = max(1, int(round(float(avg_prep))))


def import_dishes_records(
    db: Session,
    records: list[dict[str, Any]],
    *,
    restaurant_map: dict[str, Restaurant] | None = None,
    summary: ImportSummary | None = None,
    dry_run: bool = False,
) -> ImportSummary:
    """Upsert Dish records (supports both generic and twiggy_genie_v1 schemas)."""
    result = summary or ImportSummary()
    rest_lookup = dict(restaurant_map or {})

    if not rest_lookup:
        for rest in db.scalars(select(Restaurant)).all():
            if rest.external_id:
                rest_lookup[rest.external_id] = rest
            rest_lookup[str(rest.id)] = rest

    for idx, rec in enumerate(records, start=1):
        try:
            ext_id = _extract_external_id(rec)
            rest_key_raw = _first_present(rec, "restaurant_external_id", "restaurant_id")
            if rest_key_raw is None:
                raise ValueError("Missing required 'restaurant_id'.")

            rest_key = str(rest_key_raw).strip()
            restaurant = rest_lookup.get(rest_key)
            if restaurant is None and rest_key.isdigit():
                restaurant = db.get(Restaurant, int(rest_key))
            if restaurant is None:
                restaurant = db.scalar(
                    select(Restaurant).where(Restaurant.external_id == rest_key)
                )
            if restaurant is None:
                raise ValueError(f"Unknown restaurant_id '{rest_key}'.")

            name = sanitize_untrusted_text(str(rec.get("name", "")))
            if not name:
                raise ValueError("Missing required 'name'.")

            price = _parse_decimal(rec.get("price"), "price")
            is_veg, contains_egg = _parse_diet_flags(rec)
            is_jain = _parse_bool(
                _first_present(rec, "is_jain_friendly", "jain_friendly", default=False),
                default=False,
            )
            spice_level = sanitize_untrusted_text(
                str(_first_present(rec, "spice_level", default="medium"))
            ) or "medium"
            allergens = _parse_allergens(rec.get("allergens"))
            prep_time = _parse_int(
                _first_present(rec, "prep_time", "prep_minutes", default=15),
                "prep_time",
                15,
            )
            rating = _parse_float(rec.get("rating", 0.0), "rating", min_val=0, max_val=5)
            availability = _parse_bool(rec.get("availability", True), default=True)
            description = sanitize_untrusted_text(str(rec.get("description", "")))

            existing: Dish | None = None
            if ext_id is not None:
                existing = db.scalar(select(Dish).where(Dish.external_id == ext_id))
            if existing is None:
                existing = db.scalar(
                    select(Dish).where(
                        Dish.restaurant_id == restaurant.id,
                        func.lower(Dish.name) == name.lower(),
                    )
                )

            if existing is not None:
                existing.restaurant_id = restaurant.id
                existing.name = name
                existing.description = description
                existing.price = price
                existing.is_veg = is_veg
                existing.contains_egg = contains_egg
                existing.is_jain_friendly = is_jain
                existing.spice_level = spice_level
                existing.allergens = allergens
                existing.prep_time = prep_time
                existing.rating = rating
                existing.availability = availability
                if ext_id and not existing.external_id:
                    existing.external_id = ext_id
                result.dishes_updated += 1
            else:
                db.add(
                    Dish(
                        external_id=ext_id,
                        restaurant_id=restaurant.id,
                        name=name,
                        description=description,
                        price=price,
                        is_veg=is_veg,
                        contains_egg=contains_egg,
                        is_jain_friendly=is_jain,
                        spice_level=spice_level,
                        allergens=allergens,
                        prep_time=prep_time,
                        rating=rating,
                        availability=availability,
                    )
                )
                result.dishes_created += 1
        except Exception as exc:
            result.errors.append(f"Dish row #{idx}: {exc}")

    if dry_run:
        db.rollback()
    else:
        db.flush()
        _refresh_restaurant_average_prep_times(db)
        db.commit()
    return result


def discover_dataset_files(dataset_dir: Path) -> dict[str, Path | None]:
    """Locate restaurants, dishes, and intents JSON/CSV files (prefers JSON over CSV)."""
    found: dict[str, Path | None] = {
        "restaurants": None,
        "dishes": None,
        "intents": None,
    }
    if not dataset_dir.exists():
        return found

    search_dirs = [dataset_dir]
    for child in sorted(dataset_dir.iterdir()):
        if child.is_dir():
            search_dirs.append(child)

    def _rank(path: Path) -> tuple[int, str]:
        return (0 if path.suffix.lower() == ".json" else 1, path.name.lower())

    candidates: list[Path] = []
    for folder in search_dirs:
        for file_path in folder.iterdir():
            if file_path.is_file() and file_path.suffix.lower() in {".json", ".csv"}:
                candidates.append(file_path)

    for file_path in sorted(candidates, key=_rank):
        stem = file_path.stem.lower()
        if found["restaurants"] is None and "restaurant" in stem:
            found["restaurants"] = file_path
        elif found["dishes"] is None and ("dish" in stem or "menu" in stem):
            found["dishes"] = file_path
        elif found["intents"] is None and ("intent" in stem or "eval" in stem):
            found["intents"] = file_path
    return found


def ensure_dataset_seeded_if_empty(db: Session, dataset_dir: Path) -> dict[str, Any]:
    """Idempotently seed the database only when restaurants or dishes are missing.

    Safe for production startup (e.g. Render Free Tier without shell access):
    never overwrites or deletes records when both tables are already populated.
    """
    existing_restaurants = int(db.scalar(select(func.count(Restaurant.id))) or 0)
    existing_dishes = int(db.scalar(select(func.count(Dish.id))) or 0)
    if existing_restaurants > 0 and existing_dishes > 0:
        return {
            "seeded": False,
            "reason": "already_populated",
            "restaurants": existing_restaurants,
            "dishes": existing_dishes,
        }

    discovered = discover_dataset_files(dataset_dir)
    restaurants_path = discovered["restaurants"]
    dishes_path = discovered["dishes"]
    if restaurants_path is None or dishes_path is None:
        return {
            "seeded": False,
            "reason": "dataset_files_not_found",
            "restaurants": existing_restaurants,
            "dishes": existing_dishes,
        }

    summary = ImportSummary()
    rest_map, summary = import_restaurants_records(
        db,
        load_records(restaurants_path),
        summary=summary,
        dry_run=False,
    )
    summary = import_dishes_records(
        db,
        load_records(dishes_path),
        restaurant_map=rest_map,
        summary=summary,
        dry_run=False,
    )
    return {
        "seeded": True,
        "restaurants_created": summary.restaurants_created,
        "restaurants_updated": summary.restaurants_updated,
        "dishes_created": summary.dishes_created,
        "dishes_updated": summary.dishes_updated,
        "error_count": len(summary.errors),
    }
