"""Generate frontend/src/lib/dishImageManifest.json from the real dataset."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATASET_DIR = ROOT / "dataset" / "twiggy_genie_v1"
PUBLIC_DISHES_DIR = ROOT / "frontend" / "public" / "images" / "dishes"
OUTPUT_PATH = ROOT / "frontend" / "src" / "lib" / "dishImageManifest.json"


def normalize_dish_name(name: str) -> str:
    base = re.sub(r"(?:\s*\([^)]*\))+\s*$", "", str(name).strip())
    return re.sub(r"\s+", " ", base).lower().strip()


# Strictly visually verified local dish photographs (every file inspected via read_file).
# Dishes NOT listed here intentionally receive a neutral category-tinted placeholder
# instead of an unrelated dish photograph.
VERIFIED_BASE_DISHES: dict[str, dict[str, str]] = {
    "butter chicken": {
        "image": "/images/dishes/butter-chicken.jpg",
        "alt": "Butter Chicken in creamy spiced tomato gravy with rice",
        "status": "verified_exact",
        "source": "Unsplash (visually verified)",
        "category": "North Indian",
    },
    "chettinad chicken": {
        "image": "/images/dishes/chettinad-chicken.jpg",
        "alt": "Chettinad Chicken pieces cooked in spiced masala gravy with coriander",
        "status": "verified_close",
        "source": "TheMealDB Chicken Handi (visually verified spiced Indian chicken curry)",
        "category": "South Indian",
    },
    "chocolate brownie": {
        "image": "/images/dishes/chocolate-brownie.jpg",
        "alt": "Chocolate brownie topped with vanilla ice cream and fudge drizzle",
        "status": "verified_exact",
        "source": "Local studio asset (visually verified)",
        "category": "Desserts",
    },
    "dal makhani": {
        "image": "/images/dishes/dal-fry.jpg",
        "alt": "Spiced Indian lentil dal in copper kadai served with naan",
        "status": "verified_close",
        "source": "TheMealDB Dal fry (visually verified lentil dal; lighter than black urad dal)",
        "category": "North Indian",
    },
    "egg fried rice": {
        "image": "/images/dishes/egg-fried-rice.jpg",
        "alt": "Spicy fried rice tossed with scrambled egg ribbons and spring onions",
        "status": "verified_exact",
        "source": "Local studio asset (visually verified egg fried rice)",
        "category": "Chinese",
    },
    "fish fry": {
        "image": "/images/dishes/fish-fry.jpg",
        "alt": "Crispy spiced South Indian masala fish fry with curry leaves and lemon",
        "status": "verified_exact",
        "source": "Local studio asset (visually verified)",
        "category": "Seafood",
    },
    "fruit custard": {
        "image": "/images/dishes/fruit-custard.jpg",
        "alt": "Layered mango fruit custard garnished with fresh mint",
        "status": "verified_exact",
        "source": "TheMealDB layered mango custard (visually verified)",
        "category": "Desserts",
    },
    "grilled chicken bowl": {
        "image": "/images/dishes/grilled-chicken-bowl.jpg",
        "alt": "Grilled chicken pieces over leafy greens, roasted peppers, and quinoa",
        "status": "verified_exact",
        "source": "TheMealDB Chicken Quinoa Greek Salad (visually verified)",
        "category": "Healthy",
    },
    "gulab jamun": {
        "image": "/images/dishes/gulab-jamun.jpg",
        "alt": "Golden brown gulab jamun soaked in sugar syrup with pistachios",
        "status": "verified_exact",
        "source": "Cropped from local studio cat-desserts.jpg (visually verified)",
        "category": "Desserts",
    },
    "hyderabadi chicken biryani": {
        "image": "/images/dishes/hyderabadi-chicken-biryani.jpg",
        "alt": "Hyderabadi Chicken Biryani in brass handi with raita and lemon",
        "status": "verified_exact",
        "source": "Local studio asset (visually verified)",
        "category": "Biryani",
    },
    "idli sambar": {
        "image": "/images/dishes/idli-sambar.jpg",
        "alt": "Steamed idli with podi spice served alongside sambar and chutneys",
        "status": "verified_exact",
        "source": "Unsplash (visually verified idli with sambar and chutneys)",
        "category": "South Indian",
    },
    "kadai paneer": {
        "image": "/images/dishes/kadai-paneer.jpg",
        "alt": "Kadai Paneer with bell peppers and onions in spiced masala gravy",
        "status": "verified_exact",
        "source": "TheMealDB (visually verified paneer and bell pepper gravy)",
        "category": "North Indian",
    },
    "kung pao chicken": {
        "image": "/images/dishes/kung-pao-chicken.jpg",
        "alt": "Kung Pao Chicken stir-fried with roasted peanuts, scallions, and red chilies",
        "status": "verified_exact",
        "source": "TheMealDB Kung Pao Chicken (visually verified)",
        "category": "Chinese",
    },
    "masala dosa": {
        "image": "/images/dishes/masala-dosa.jpg",
        "alt": "Crispy golden masala dosa with potato filling, sambar, and chutneys",
        "status": "verified_exact",
        "source": "Local studio asset (visually verified)",
        "category": "South Indian",
        "shared_group": "masala_dosa_variant",
    },
    "medu vada": {
        "image": "/images/dishes/medu-vada.jpg",
        "alt": "Crispy golden medu vada lentil doughnut on banana leaf with sambar and chutneys",
        "status": "verified_exact",
        "source": "Unsplash (visually verified medu vada)",
        "category": "South Indian",
    },
    "mutton biryani": {
        "image": "/images/dishes/mutton-biryani.jpg",
        "alt": "Spiced mutton biryani served in steel-copper handi with raita and lemon",
        "status": "verified_exact",
        "source": "TheMealDB Lamb Biryani (visually verified)",
        "category": "Biryani",
    },
    "mysore masala dosa": {
        "image": "/images/dishes/masala-dosa.jpg",
        "alt": "Crispy Mysore masala dosa with red garlic chutney layer, potato filling, and sambar",
        "status": "verified_exact_variant",
        "source": "Local studio asset (visually verified red chutney inside dosa)",
        "category": "South Indian",
        "shared_group": "masala_dosa_variant",
    },
    "paneer butter masala": {
        "image": "/images/dishes/paneer-butter-masala.jpg",
        "alt": "Paneer cubes in creamy orange butter masala gravy with garlic naan",
        "status": "verified_exact",
        "source": "Local studio asset (visually verified)",
        "category": "North Indian",
    },
    "pani puri": {
        "image": "/images/dishes/pani-puri.jpg",
        "alt": "Crispy pani puri shells served with spiced mint water, tamarind chutney, and sev",
        "status": "verified_exact",
        "source": "Local studio asset (visually verified)",
        "category": "Street Food",
    },
    "pav bhaji": {
        "image": "/images/dishes/pav-bhaji.jpg",
        "alt": "Mumbai pav bhaji topped with butter alongside toasted pav buns and lime",
        "status": "verified_exact",
        "source": "Local studio asset (visually verified)",
        "category": "Street Food",
    },
    "prawn curry": {
        "image": "/images/dishes/prawn-curry.jpg",
        "alt": "Coastal prawn curry in clay pot with steamed white rice",
        "status": "verified_exact",
        "source": "Local studio asset (visually verified)",
        "category": "Seafood",
    },
    "quinoa salad": {
        "image": "/images/dishes/quinoa-salad.jpg",
        "alt": "Fresh quinoa salad bowl with avocado, edamame, cucumber, and roasted sweet potato",
        "status": "verified_exact",
        "source": "Local studio asset (visually verified)",
        "category": "Healthy",
    },
    "rasmalai": {
        "image": "/images/dishes/rasmalai.jpg",
        "alt": "Soft saffron rasmalai patties in chilled cardamom milk with pistachios",
        "status": "verified_exact",
        "source": "Cropped from local studio cat-desserts.jpg (visually verified)",
        "category": "Desserts",
    },
    "rogan josh": {
        "image": "/images/dishes/rogan-josh.jpg",
        "alt": "Slow-cooked lamb rogan josh curry in kadai served with rice",
        "status": "verified_exact",
        "source": "TheMealDB Lamb Rogan josh (visually verified)",
        "category": "North Indian",
    },
    "veg dum biryani": {
        "image": "/images/dishes/veg-dum-biryani.jpg",
        "alt": "Vegetarian saffron dum biryani in copper handi topped with cashews and fried onions",
        "status": "verified_exact",
        "source": "Cropped from local studio hero-spread.jpg (visually verified)",
        "category": "Biryani",
    },
    "veg hakka noodles": {
        "image": "/images/dishes/veg-hakka-noodles.jpg",
        "alt": "Stir-fried vegetable hakka noodles garnished with bell peppers and scallions",
        "status": "verified_exact",
        "source": "Local studio asset (visually verified)",
        "category": "Chinese",
    },
}

UNVERIFIED_CATEGORIES: dict[str, str] = {
    "aloo paratha": "North Indian",
    "bhel puri": "Street Food",
    "chicken kathi roll": "Street Food",
    "chilli paneer": "Chinese",
    "chole bhature": "North Indian",
    "crab masala": "Seafood",
    "dabeli": "Street Food",
    "egg biryani": "Biryani",
    "jeera rice": "North Indian",
    "lemon rice": "South Indian",
    "millet khichdi": "Healthy",
    "paneer biryani": "Biryani",
    "paneer tikka salad": "Healthy",
    "peanut chikki": "Desserts",
    "rava upma": "South Indian",
    "schezwan fried rice": "Chinese",
    "sprouts chaat": "Healthy",
    "vada pav": "Street Food",
    "veg manchurian": "Chinese",
    "veg thali": "North Indian",
}

RESTAURANT_CUISINE_POOLS: dict[str, list[tuple[str, str]]] = {
    "biryani": [
        ("/images/dishes/hyderabadi-chicken-biryani.jpg", "Hyderabadi chicken biryani spread"),
        ("/images/dishes/veg-dum-biryani.jpg", "Vegetarian saffron dum biryani"),
        ("/images/dishes/mutton-biryani.jpg", "Spiced mutton biryani in handi"),
    ],
    "south indian": [
        ("/images/dishes/masala-dosa.jpg", "Crispy masala dosa with chutneys"),
        ("/images/dishes/idli-sambar.jpg", "Steamed idli served with sambar"),
        ("/images/dishes/medu-vada.jpg", "Golden medu vada on banana leaf"),
    ],
    "north indian": [
        ("/images/dishes/paneer-butter-masala.jpg", "Paneer butter masala with naan"),
        ("/images/dishes/butter-chicken.jpg", "Creamy butter chicken with rice"),
        ("/images/dishes/kadai-paneer.jpg", "Kadai paneer with bell peppers"),
        ("/images/dishes/dal-fry.jpg", "Spiced lentil dal with naan"),
        ("/images/dishes/rogan-josh.jpg", "Rich lamb rogan josh curry"),
    ],
    "chinese": [
        ("/images/dishes/veg-hakka-noodles.jpg", "Stir-fried vegetable hakka noodles"),
        ("/images/dishes/kung-pao-chicken.jpg", "Kung Pao chicken with peanuts"),
        ("/images/dishes/egg-fried-rice.jpg", "Spicy egg fried rice"),
    ],
    "street food": [
        ("/images/dishes/pav-bhaji.jpg", "Buttered Mumbai pav bhaji"),
        ("/images/dishes/pani-puri.jpg", "Crispy pani puri platter"),
    ],
    "seafood": [
        ("/images/dishes/prawn-curry.jpg", "Coastal prawn curry with rice"),
        ("/images/dishes/fish-fry.jpg", "Crispy spiced masala fish fry"),
    ],
    "healthy": [
        ("/images/dishes/quinoa-salad.jpg", "Fresh quinoa and avocado bowl"),
        ("/images/dishes/grilled-chicken-bowl.jpg", "Grilled chicken quinoa salad"),
    ],
    "desserts": [
        ("/images/dishes/gulab-jamun.jpg", "Syrup-soaked gulab jamun"),
        ("/images/dishes/rasmalai.jpg", "Chilled saffron rasmalai"),
        ("/images/dishes/chocolate-brownie.jpg", "Chocolate brownie with ice cream"),
        ("/images/dishes/fruit-custard.jpg", "Layered mango fruit custard"),
    ],
}


def stable_index(seed: str, length: int) -> int:
    h = 0
    for ch in seed:
        h = (h * 31 + ord(ch)) & 0xFFFFFFFF
    return h % length


def main() -> None:
    dishes = json.loads((DATASET_DIR / "dishes.json").read_text(encoding="utf-8"))
    restaurants = json.loads((DATASET_DIR / "restaurants.json").read_text(encoding="utf-8"))

    # Verify every image path referenced in VERIFIED_BASE_DISHES exists locally.
    for base, meta in VERIFIED_BASE_DISHES.items():
        rel = meta["image"].removeprefix("/images/dishes/")
        fp = PUBLIC_DISHES_DIR / rel
        if not fp.is_file() or fp.stat().st_size == 0:
            raise SystemExit(f"Missing verified image file for {base}: {fp}")

    dish_id_map: dict[str, str] = {}
    unmatched_bases: dict[str, dict[str, object]] = {}

    for dish in dishes:
        dish_id = dish["id"]
        norm = normalize_dish_name(dish["name"])
        if norm in VERIFIED_BASE_DISHES:
            dish_id_map[dish_id] = norm
        else:
            cat = UNVERIFIED_CATEGORIES.get(norm, "General")
            entry = unmatched_bases.setdefault(
                norm,
                {
                    "status": "placeholder_no_verified_photo",
                    "category": cat,
                    "dish_count": 0,
                },
            )
            entry["dish_count"] = int(entry["dish_count"]) + 1  # type: ignore[arg-type]

    restaurant_id_map: dict[str, dict[str, str]] = {}
    for rest in restaurants:
        rid = rest["id"]
        cuisine_key = rest["cuisine"].strip().lower()
        pool = RESTAURANT_CUISINE_POOLS.get(cuisine_key, [])
        if pool:
            img, desc = pool[stable_index(rid, len(pool))]
            restaurant_id_map[rid] = {
                "image": img,
                "alt": f"{rest['name']} — {desc}",
                "cuisine": rest["cuisine"],
            }

    manifest = {
        "version": 2,
        "dataset": "twiggy_genie_v1",
        "total_dishes": len(dishes),
        "verified_dish_records": len(dish_id_map),
        "placeholder_dish_records": len(dishes) - len(dish_id_map),
        "verified_base_count": len(VERIFIED_BASE_DISHES),
        "placeholder_base_count": len(unmatched_bases),
        "dishes_by_base": VERIFIED_BASE_DISHES,
        "unverified_categories": UNVERIFIED_CATEGORIES,
        "unmatched_bases": dict(sorted(unmatched_bases.items())),
        "dish_id_map": dish_id_map,
        "restaurant_id_map": restaurant_id_map,
    }

    OUTPUT_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(
        f"Wrote {OUTPUT_PATH.name}: "
        f"{len(dish_id_map)}/{len(dishes)} dishes mapped to {len(VERIFIED_BASE_DISHES)} verified base dishes; "
        f"{len(dishes) - len(dish_id_map)} dishes across {len(unmatched_bases)} bases assigned neutral placeholder; "
        f"{len(restaurant_id_map)}/{len(restaurants)} restaurants mapped."
    )


if __name__ == "__main__":
    main()
