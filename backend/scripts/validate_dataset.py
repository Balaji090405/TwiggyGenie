"""CLI script to validate supplied restaurant, dish, and intent dataset files."""

import argparse
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import sys
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.dataset_importer import (  # noqa: E402
    TARGET_DISH_COUNT,
    TARGET_INTENT_COUNT,
    TARGET_RESTAURANT_COUNT,
    discover_dataset_files,
    load_records,
)


def _get(rec: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in rec and rec[key] is not None and str(rec[key]).strip() != "":
            return rec[key]
    return None


def _validate_restaurants(records: list[dict[str, Any]]) -> tuple[set[str], list[str]]:
    errors: list[str] = []
    ids: set[str] = set()
    for idx, rec in enumerate(records, start=1):
        ext_id = str(_get(rec, "external_id", "id") or "").strip()
        if ext_id:
            if ext_id in ids:
                errors.append(f"Restaurant row #{idx}: duplicate id '{ext_id}'.")
            ids.add(ext_id)
        if not _get(rec, "name"):
            errors.append(f"Restaurant row #{idx}: missing required 'name'.")
        if not _get(rec, "city"):
            errors.append(f"Restaurant row #{idx}: missing required 'city'.")
        lat_val = _get(rec, "latitude", "lat")
        lon_val = _get(rec, "longitude", "lng", "lon")
        if lat_val is None:
            errors.append(f"Restaurant row #{idx}: missing required 'latitude'/'lat'.")
        else:
            try:
                lat = float(lat_val)
                if not -90 <= lat <= 90:
                    errors.append(f"Restaurant row #{idx}: latitude {lat} out of range.")
            except (TypeError, ValueError):
                errors.append(f"Restaurant row #{idx}: invalid latitude '{lat_val}'.")
        if lon_val is None:
            errors.append(f"Restaurant row #{idx}: missing required 'longitude'/'lng'.")
        else:
            try:
                lon = float(lon_val)
                if not -180 <= lon <= 180:
                    errors.append(f"Restaurant row #{idx}: longitude {lon} out of range.")
            except (TypeError, ValueError):
                errors.append(f"Restaurant row #{idx}: invalid longitude '{lon_val}'.")
        rating_val = _get(rec, "rating")
        if rating_val is not None:
            try:
                rating = float(rating_val)
                if not 0 <= rating <= 5:
                    errors.append(f"Restaurant row #{idx}: rating {rating} out of range.")
            except (TypeError, ValueError):
                errors.append(f"Restaurant row #{idx}: invalid rating '{rating_val}'.")
    return ids, errors


def _validate_dishes(
    records: list[dict[str, Any]],
    known_restaurant_ids: set[str],
) -> list[str]:
    errors: list[str] = []
    for idx, rec in enumerate(records, start=1):
        rest_id = str(_get(rec, "restaurant_external_id", "restaurant_id") or "").strip()
        if not rest_id:
            errors.append(f"Dish row #{idx}: missing required 'restaurant_id'.")
        elif known_restaurant_ids and rest_id not in known_restaurant_ids:
            errors.append(f"Dish row #{idx}: unknown restaurant_id '{rest_id}'.")
        if not _get(rec, "name"):
            errors.append(f"Dish row #{idx}: missing required 'name'.")
        price_val = _get(rec, "price")
        try:
            price = Decimal(str(price_val).strip())
            if price < 0:
                errors.append(f"Dish row #{idx}: price must be non-negative.")
        except (InvalidOperation, ValueError, AttributeError):
            errors.append(f"Dish row #{idx}: invalid price '{price_val}'.")
        veg_type = _get(rec, "veg_type")
        if veg_type is not None and str(veg_type).strip().lower() not in {"veg", "egg", "eggetarian", "nonveg"}:
            errors.append(f"Dish row #{idx}: invalid veg_type '{veg_type}'.")
    return errors


def _validate_intents(records: list[dict[str, Any]]) -> list[str]:
    errors: list[str] = []
    for idx, rec in enumerate(records, start=1):
        prompt = _get(rec, "text", "intent", "query", "prompt", "user_message")
        if not prompt:
            errors.append(f"Intent row #{idx}: missing text/intent/query/prompt field.")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Twiggy dataset files.")
    parser.add_argument(
        "--dir",
        type=Path,
        default=PROJECT_ROOT / "dataset",
        help="Directory containing supplied JSON/CSV dataset files.",
    )
    args = parser.parse_args()

    found = discover_dataset_files(args.dir)
    report: dict[str, Any] = {
        "dataset_dir": str(args.dir),
        "targets": {
            "restaurants": TARGET_RESTAURANT_COUNT,
            "dishes": TARGET_DISH_COUNT,
            "intents": TARGET_INTENT_COUNT,
        },
        "files_found": {k: (str(v) if v else None) for k, v in found.items()},
        "counts": {"restaurants": 0, "dishes": 0, "intents": 0},
        "targets_matched": {"restaurants": False, "dishes": False, "intents": False},
        "errors": [],
        "status": "missing_files",
    }

    known_rest_ids: set[str] = set()
    if found["restaurants"]:
        rest_records = load_records(found["restaurants"])
        report["counts"]["restaurants"] = len(rest_records)
        known_rest_ids, rest_errors = _validate_restaurants(rest_records)
        report["errors"].extend(rest_errors)

    if found["dishes"]:
        dish_records = load_records(found["dishes"])
        report["counts"]["dishes"] = len(dish_records)
        report["errors"].extend(_validate_dishes(dish_records, known_rest_ids))

    if found["intents"]:
        intent_records = load_records(found["intents"])
        report["counts"]["intents"] = len(intent_records)
        report["errors"].extend(_validate_intents(intent_records))

    for key, target in report["targets"].items():
        report["targets_matched"][key] = report["counts"][key] == target

    if any(found.values()):
        report["status"] = "valid" if not report["errors"] else "invalid"

    print(json.dumps(report, indent=2))
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
