"""Automated validator for Twiggy dish-specific and restaurant image mappings.

Checks:
1. Every dataset dish (3,000 records) resolves to either a verified dish-specific
   image or an explicit neutral placeholder (never an unrelated dish photo).
2. Every mapped image path exists on disk, is non-empty, and has a valid JPEG header.
3. No broken references and no orphaned files inside frontend/public/images/dishes/.
4. No accidental duplicate image mappings across unrelated base dishes (only
   explicitly allow-listed variants via ``shared_group`` may share a photo).
5. Every dish_id in dish_id_map and restaurant_id in restaurant_id_map exists in
   the real dataset.
6. Every mapped image carries non-empty alt text describing the actual dish.
7. Generates a Markdown report: Dish ID | Dish Name | Image Path | Mapping Status.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATASET_DIR = ROOT / "dataset" / "twiggy_genie_v1"
MANIFEST_PATH = ROOT / "frontend" / "src" / "lib" / "dishImageManifest.json"
PUBLIC_DIR = ROOT / "frontend" / "public"
DISHES_IMG_DIR = PUBLIC_DIR / "images" / "dishes"
REPORT_PATH = ROOT / "backend" / "evals" / "outputs" / "image_mapping_report.md"


def normalize_dish_name(name: str) -> str:
    base = re.sub(r"(?:\s*\([^)]*\))+\s*$", "", str(name).strip())
    return re.sub(r"\s+", " ", base).lower().strip()


def is_valid_jpeg(path: Path) -> bool:
    try:
        header = path.read_bytes()[:3]
        return len(header) == 3 and header[:2] == b"\xff\xd8" and path.stat().st_size > 1000
    except OSError:
        return False


def main() -> int:
    errors: list[str] = []
    warnings: list[str] = []

    dishes = json.loads((DATASET_DIR / "dishes.json").read_text(encoding="utf-8"))
    restaurants = json.loads((DATASET_DIR / "restaurants.json").read_text(encoding="utf-8"))
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))

    dish_by_id = {d["id"]: d for d in dishes}
    rest_by_id = {r["id"]: r for r in restaurants}

    dishes_by_base: dict[str, dict[str, str]] = manifest["dishes_by_base"]
    dish_id_map: dict[str, str] = manifest["dish_id_map"]
    restaurant_id_map: dict[str, dict[str, str]] = manifest["restaurant_id_map"]

    # 1. Check all mapped dish IDs exist in dataset
    for did, base_key in dish_id_map.items():
        if did not in dish_by_id:
            errors.append(f"dish_id_map references unknown dish ID: {did}")
        if base_key not in dishes_by_base:
            errors.append(f"dish_id_map[{did}] references unknown base key: {base_key}")
        else:
            actual_norm = normalize_dish_name(dish_by_id[did]["name"]) if did in dish_by_id else ""
            if actual_norm and actual_norm != base_key:
                errors.append(
                    f"Mismatch for {did} ({dish_by_id[did]['name']}): mapped to '{base_key}' != '{actual_norm}'"
                )

    # 2. Check all verified images exist, are valid JPEGs, and have alt descriptions
    image_usage: dict[str, list[tuple[str, str]]] = defaultdict(list)
    used_dish_files: set[str] = set()

    for base_key, meta in dishes_by_base.items():
        img = meta.get("image", "")
        alt = meta.get("alt", "").strip()
        if not img.startswith("/images/dishes/"):
            errors.append(f"Base '{base_key}' image path invalid: {img}")
            continue
        if not alt:
            errors.append(f"Base '{base_key}' missing alt description")
        fp = PUBLIC_DIR / img.lstrip("/")
        if not fp.is_file():
            errors.append(f"Missing image file for '{base_key}': {fp}")
        elif not is_valid_jpeg(fp):
            errors.append(f"Invalid or tiny JPEG for '{base_key}': {fp}")
        used_dish_files.add(fp.name)
        image_usage[img].append((base_key, meta.get("shared_group", "")))

    # 3. Check for duplicate image mappings across unrelated base dishes
    for img, owners in image_usage.items():
        if len(owners) > 1:
            groups = {grp for _, grp in owners}
            if "" in groups or len(groups) > 1:
                errors.append(
                    f"Duplicate image '{img}' shared across unrelated base dishes: {[o[0] for o in owners]}"
                )
            else:
                warnings.append(
                    f"Intentional variant share for '{img}' (group={next(iter(groups))}): {[o[0] for o in owners]}"
                )

    # 4. Check dietary visual safety: egg-bearing photos must not map to veg dishes
    if "/images/dishes/egg-fried-rice.jpg" in image_usage:
        for did, base_key in dish_id_map.items():
            if dishes_by_base[base_key]["image"] == "/images/dishes/egg-fried-rice.jpg":
                if dish_by_id[did]["veg_type"] == "veg":
                    errors.append(
                        f"DIETARY VISUAL ERROR: egg-fried-rice.jpg mapped to veg dish {did} ({dish_by_id[did]['name']})"
                    )

    # 5. Check orphaned files in dishes dir
    disk_files = {p.name for p in DISHES_IMG_DIR.glob("*") if p.is_file()}
    orphans = sorted(disk_files - used_dish_files)
    if orphans:
        warnings.append(f"Unused image files in {DISHES_IMG_DIR}: {orphans}")

    # 6. Check restaurant cover mappings
    for rid, meta in restaurant_id_map.items():
        if rid not in rest_by_id:
            errors.append(f"restaurant_id_map references unknown restaurant ID: {rid}")
        fp = PUBLIC_DIR / meta["image"].lstrip("/")
        if not fp.is_file() or not is_valid_jpeg(fp):
            errors.append(f"Invalid restaurant image for {rid}: {fp}")
        if not meta.get("alt", "").strip():
            errors.append(f"Restaurant {rid} missing alt text")

    missing_rests = sorted(set(rest_by_id) - set(restaurant_id_map))
    if missing_rests:
        errors.append(f"Unmapped restaurants: {missing_rests[:10]}")

    # 7. Coverage stats & Markdown report
    verified_count = 0
    placeholder_count = 0
    base_summary: dict[str, tuple[str, str, int, str]] = {}
    rows_sample: list[str] = []

    for idx, dish in enumerate(dishes):
        did = dish["id"]
        dname = dish["name"]
        norm = normalize_dish_name(dname)
        if did in dish_id_map:
            meta = dishes_by_base[dish_id_map[did]]
            img_path = meta["image"]
            status = meta["status"]
            verified_count += 1
        else:
            img_path = "(neutral category placeholder)"
            status = "placeholder_no_verified_photo"
            placeholder_count += 1

        if norm in base_summary:
            p, s, cnt, sample_id = base_summary[norm]
            base_summary[norm] = (p, s, cnt + 1, sample_id)
        else:
            base_summary[norm] = (img_path, status, 1, did)

        # Include first 120 rows plus all key requested dishes in full table preview
        if idx < 120:
            rows_sample.append(f"| {did} | {dname} | `{img_path}` | `{status}` |")

    # Explicitly verify named example dishes from user request
    priority_examples = [
        "idli sambar",
        "medu vada",
        "masala dosa",
        "lemon rice",
        "chettinad chicken",
        "paneer butter masala",
    ]
    example_rows: list[str] = []
    for ex in priority_examples:
        matches = [d for d in dishes if normalize_dish_name(d["name"]) == ex]
        if matches:
            sample = matches[0]
            if sample["id"] in dish_id_map:
                meta = dishes_by_base[dish_id_map[sample["id"]]]
                example_rows.append(
                    f"| {sample['id']} | {sample['name']} | `{meta['image']}` | `{meta['status']}` |"
                )
            else:
                example_rows.append(
                    f"| {sample['id']} | {sample['name']} | `(neutral category placeholder)` | `placeholder_no_verified_photo` |"
                )

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Twiggy Dish Image Mapping Validation Report",
        "",
        f"- **Dataset dishes checked:** {len(dishes)}",
        f"- **Verified dish-specific photo records:** {verified_count} ({verified_count / len(dishes) * 100:.1f}%)",
        f"- **Explicit neutral placeholder records:** {placeholder_count} ({placeholder_count / len(dishes) * 100:.1f}%)",
        f"- **Unique base dishes with verified photos:** {len(dishes_by_base)} / {len(base_summary)}",
        f"- **Restaurants mapped by ID:** {len(restaurant_id_map)} / {len(restaurants)}",
        f"- **Errors:** {len(errors)}",
        f"- **Warnings:** {len(warnings)}",
        "",
        "## Priority Examples Check",
        "",
        "| Dish ID | Dish Name | Image Path | Mapping Status |",
        "|---|---|---|---|",
        *example_rows,
        "",
        f"## All {len(base_summary)} Base Dishes Summary",
        "",
        "| Dish ID (sample) | Dish Name | Image Path | Mapping Status | Count |",
        "|---|---|---|---|---|",
    ]
    for norm in sorted(base_summary):
        img_path, status, cnt, sample_id = base_summary[norm]
        lines.append(f"| {sample_id} | {norm.title()} | `{img_path}` | `{status}` | {cnt} |")

    if warnings:
        lines.extend(["", "## Warnings", *[f"- {w}" for w in warnings]])
    if errors:
        lines.extend(["", "## Errors", *[f"- {e}" for e in errors]])

    lines.extend([
        "",
        "## Sample Dish Records (First 120 of 3,000)",
        "",
        "| Dish ID | Dish Name | Image Path | Mapping Status |",
        "|---|---|---|---|",
        *rows_sample,
        "",
    ])

    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")

    print(f"VALIDATED {len(dishes)} dishes, {len(restaurants)} restaurants")
    print(f"  Verified photos:      {verified_count} records ({len(dishes_by_base)}/{len(base_summary)} base dishes)")
    print(f"  Neutral placeholders: {placeholder_count} records ({len(base_summary) - len(dishes_by_base)} base dishes)")
    print(f"  Warnings: {len(warnings)}")
    for w in warnings:
        print(f"    WARN: {w}")
    print(f"  Errors:   {len(errors)}")
    for e in errors:
        print(f"    ERR:  {e}")
    print(f"  Report:   {REPORT_PATH}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
