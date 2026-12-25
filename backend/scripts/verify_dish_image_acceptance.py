"""Final acceptance test comparing original dataset against dish/restaurant manifests."""

from __future__ import annotations

import json
import struct
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "dataset" / "twiggy_genie_v1"
PUBLIC = ROOT / "frontend" / "public"
DISH_MANIFEST = PUBLIC / "images" / "dish-image-manifest.json"
REST_MANIFEST = PUBLIC / "images" / "restaurant-image-manifest.json"
RUNTIME_MANIFEST = ROOT / "frontend" / "src" / "lib" / "dishImageManifest.json"
REPORT_JSON = ROOT / "reports" / "dish_image_coverage_report.json"


def valid_jpeg(path: Path) -> bool:
    if not path.is_file():
        return False
    b = path.read_bytes()
    if len(b) < 1000 or b[:2] != b"\xff\xd8":
        return False
    # Verify non-HTML payload
    return not b[:32].lstrip().lower().startswith((b"<!doctype", b"<html"))


def jpeg_dims(path: Path) -> tuple[int | None, int | None]:
    data = path.read_bytes()
    i = 2
    while i < len(data) - 9:
        if data[i] != 0xFF:
            i += 1
            continue
        m = data[i + 1]
        if m in (0xD8, 0xD9) or (0xD0 <= m <= 0xD7):
            i += 2
            continue
        ln = struct.unpack(">H", data[i + 2 : i + 4])[0]
        if ln < 2:
            break
        if m in (0xC0, 0xC1, 0xC2):
            h, w = struct.unpack(">HH", data[i + 5 : i + 9])
            return w, h
        i += 2 + ln
    return None, None


def main() -> int:
    dishes = json.loads((DATASET / "dishes.json").read_text(encoding="utf-8"))
    rests = json.loads((DATASET / "restaurants.json").read_text(encoding="utf-8"))
    dm = json.loads(DISH_MANIFEST.read_text(encoding="utf-8"))
    rm = json.loads(REST_MANIFEST.read_text(encoding="utf-8"))
    rt = json.loads(RUNTIME_MANIFEST.read_text(encoding="utf-8"))
    rep = json.loads(REPORT_JSON.read_text(encoding="utf-8"))

    failures: list[str] = []

    if len(dm) != len(dishes):
        failures.append(f"Dish manifest count {len(dm)} != dataset {len(dishes)}")
    if len(rm) != len(rests):
        failures.append(f"Restaurant manifest count {len(rm)} != dataset {len(rests)}")

    verified = 0
    pending = 0
    broken = 0
    checked_files: dict[str, bool] = {}
    base_to_img: dict[str, set[str]] = defaultdict(set)
    img_to_bases: dict[str, set[str]] = defaultdict(set)
    dims_too_small: list[str] = []

    for d in dishes:
        did = d["id"]
        entry = dm.get(did)
        if not entry:
            failures.append(f"Missing dish mapping for {did}")
            continue
        if entry["dish_name"] != d["name"]:
            failures.append(f"Name mismatch for {did}: {entry['dish_name']} != {d['name']}")
        if entry["restaurant_id"] != d["restaurant_id"]:
            failures.append(f"Restaurant mismatch for {did}")
        if entry["veg_type"] != d["veg_type"]:
            failures.append(f"Diet mismatch for {did}")

        img = entry.get("image")
        status = entry.get("status")
        if status == "verified":
            verified += 1
        else:
            pending += 1

        if not img:
            broken += 1
            continue

        if img not in checked_files:
            fp = PUBLIC / img.lstrip("/")
            ok = valid_jpeg(fp)
            checked_files[img] = ok
            if ok:
                w, h = jpeg_dims(fp)
                if w is None or h is None or w < 300 or h < 200:
                    dims_too_small.append(f"{img} ({w}x{h})")
        if not checked_files[img]:
            broken += 1
            failures.append(f"Broken image for {did}: {img}")

        base = entry["base_dish"]
        base_to_img[base].add(img)
        img_to_bases[img].add(base)

    # Ensure each base dish maps consistently to one image
    for base, imgs in base_to_img.items():
        if len(imgs) > 1:
            failures.append(f"Inconsistent images for base '{base}': {imgs}")

    # Allow only masala dosa / mysore masala dosa intentional share
    allowed_shares = {frozenset({"masala dosa", "mysore masala dosa"})}
    accidental_dups = 0
    for img, bases in img_to_bases.items():
        if len(bases) > 1 and frozenset(bases) not in allowed_shares:
            accidental_dups += 1
            failures.append(f"Accidental duplicate image '{img}' across unrelated bases: {sorted(bases)}")

    if dims_too_small:
        failures.append(f"Images below 300x200: {dims_too_small}")

    # Runtime manifest consistency
    if rt["verified_dish_records"] != verified:
        failures.append(f"Runtime manifest verified {rt['verified_dish_records']} != {verified}")

    # Restaurant manifest checks
    rest_broken = 0
    for r in rests:
        re_entry = rm.get(r["id"])
        if not re_entry or not valid_jpeg(PUBLIC / re_entry["image"].lstrip("/")):
            rest_broken += 1
            failures.append(f"Broken restaurant cover for {r['id']}")
        if re_entry and re_entry.get("is_actual_premises") is not False:
            failures.append(f"Restaurant {r['id']} wrongly claims actual premises")

    print("=== TWIGGY DISH IMAGE COVERAGE ACCEPTANCE TEST ===")
    print(f"Total dishes in dataset:         {len(dishes)}")
    print(f"Total dish image mappings:       {len(dm)}")
    print(f"Valid unique local image files:  {sum(checked_files.values())} / {len(checked_files)}")
    print(f"Verified dish matches:           {verified} ({verified/len(dishes)*100:.2f}%)")
    print(f"Pending images:                  {pending}")
    print(f"Broken image references:         {broken}")
    print(f"Accidental duplicate mappings:   {accidental_dups}")
    print(f"Base dishes covered:             {len(base_to_img)} / 46")
    print(f"Restaurants mapped (valid):      {len(rm) - rest_broken} / {len(rests)}")
    print(f"Report JSON summary errors:      {len(rep['summary']['errors'])}")
    print(f"ACCEPTANCE FAILURES:             {len(failures)}")
    for f in failures:
        print(f"  FAIL: {f}")
    return 1 if failures or pending or broken or accidental_dups else 0


if __name__ == "__main__":
    raise SystemExit(main())
