"""Complete 3,000-dish and 120-restaurant image manifest builder & quality validator.

Reads:
  - dataset/twiggy_genie_v1/dishes.json (3,000 dishes)
  - dataset/twiggy_genie_v1/restaurants.json (120 restaurants)
  - frontend/public/images/dishes/*.jpg (visually verified local dish assets)
  - frontend/src/lib/openverseAttributions.json (CC license metadata)

Writes:
  - frontend/public/images/dish-image-manifest.json (all 3,000 dish IDs)
  - frontend/public/images/restaurant-image-manifest.json (all 120 restaurant IDs)
  - frontend/src/lib/dishImageManifest.json (compact runtime manifest for Next.js)
  - reports/dish_image_coverage_report.json (machine-readable coverage report)
  - reports/dish_image_coverage_report.md (human-readable report with all 3,000 IDs)

Rules enforced:
  - Zero fabricated URLs.
  - Zero unrelated dish image assignments (pending dishes stay explicit ``pending`` with ``image: null``).
  - Dietary visual safety: egg/meat/seafood photos are strictly forbidden on ``veg`` dishes.
  - Pure-Python image integrity checks (JPEG/PNG/WebP header, non-HTML, file size, dimensions).
"""

from __future__ import annotations

import json
import re
import struct
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATASET_DIR = ROOT / "dataset" / "twiggy_genie_v1"
PUBLIC_DIR = ROOT / "frontend" / "public"
DISHES_IMG_DIR = PUBLIC_DIR / "images" / "dishes"
ATTR_PATH = ROOT / "frontend" / "src" / "lib" / "openverseAttributions.json"

PUBLIC_DISH_MANIFEST = PUBLIC_DIR / "images" / "dish-image-manifest.json"
PUBLIC_REST_MANIFEST = PUBLIC_DIR / "images" / "restaurant-image-manifest.json"
RUNTIME_MANIFEST = ROOT / "frontend" / "src" / "lib" / "dishImageManifest.json"
REPORTS_DIR = ROOT / "reports"
REPORT_JSON = REPORTS_DIR / "dish_image_coverage_report.json"
REPORT_MD = REPORTS_DIR / "dish_image_coverage_report.md"


def normalize_dish_name(name: str) -> str:
    """Strip trailing portion/variant tags such as '(Regular)', '(Combo)', '(Coastal)'."""
    base = re.sub(r"(?:\s*\([^)]*\))+\s*$", "", str(name).strip())
    return re.sub(r"\s+", " ", base).lower().strip()


def inspect_image_file(path: Path) -> tuple[bool, str, int | None, int | None, int]:
    """Validate image file readability, binary format, and pixel dimensions without Pillow."""
    if not path.is_file():
        return False, "missing", None, None, 0
    data = path.read_bytes()
    size = len(data)
    if size < 1000:
        return False, "too_small", None, None, size
    head_low = data[:64].lstrip().lower()
    if head_low.startswith((b"<!doctype", b"<html", b"<head", b"<?xml", b"{")):
        return False, "html_or_text_payload", None, None, size

    # PNG
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        w, h = struct.unpack(">II", data[16:24])
        return True, "png", w, h, size

    # WebP (RIFF....WEBP)
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return True, "webp", None, None, size

    # JPEG
    if data[:2] == b"\xff\xd8":
        i = 2
        w: int | None = None
        h: int | None = None
        while i < len(data) - 9:
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xD8, 0xD9) or (0xD0 <= marker <= 0xD7):
                i += 2
                continue
            seg_len = struct.unpack(">H", data[i + 2 : i + 4])[0]
            if seg_len < 2:
                break
            if marker in (0xC0, 0xC1, 0xC2):
                h, w = struct.unpack(">HH", data[i + 5 : i + 9])
                break
            i += 2 + seg_len
        return True, "jpeg", w, h, size

    return False, "unknown_format", None, None, size


# Strictly visually inspected & verified base dish photo mappings.
# ``diet_class`` guards against cross-diet visual contamination (e.g. egg photo on veg dish).
VERIFIED_BASE_DISHES: dict[str, dict[str, str]] = {
    "aloo paratha": {
        "image": "/images/dishes/aloo-paratha.jpg",
        "alt": "Golden flaky Aloo Paratha stuffed with spiced potato and coriander",
        "status": "verified",
        "match_quality": "exact",
        "source": "Openverse / Flickr (CC BY-SA)",
        "license": "CC BY-SA",
        "category": "North Indian",
        "diet_class": "veg",
    },
    "bhel puri": {
        "image": "/images/dishes/bhel-puri.jpg",
        "alt": "Crispy Bhel Puri with puffed rice, sev, tamarind chutney, and onions",
        "status": "verified",
        "match_quality": "exact",
        "source": "Openverse / Flickr (CC BY-ND)",
        "license": "CC BY-ND",
        "category": "Street Food",
        "diet_class": "veg",
    },
    "butter chicken": {
        "image": "/images/dishes/butter-chicken.jpg",
        "alt": "Butter Chicken in creamy spiced tomato gravy served with rice",
        "status": "verified",
        "match_quality": "exact",
        "source": "Unsplash (visually verified)",
        "license": "Unsplash License",
        "category": "North Indian",
        "diet_class": "nonveg",
    },
    "chettinad chicken": {
        "image": "/images/dishes/chettinad-chicken.jpg",
        "alt": "Chettinad-style spiced chicken curry garnished with fresh coriander",
        "status": "verified",
        "match_quality": "close",
        "source": "TheMealDB Chicken Handi (visually verified spiced Indian chicken curry)",
        "license": "TheMealDB public API",
        "category": "South Indian",
        "diet_class": "nonveg",
    },
    "chicken kathi roll": {
        "image": "/images/dishes/chicken-kathi-roll.jpg",
        "alt": "Sliced golden Chicken Kathi Roll served with chutney and pickled onions",
        "status": "verified",
        "match_quality": "exact",
        "source": "Openverse / Flickr (CC BY-SA)",
        "license": "CC BY-SA",
        "category": "Street Food",
        "diet_class": "nonveg",
    },
    "chilli paneer": {
        "image": "/images/dishes/chilli-paneer.jpg",
        "alt": "Indo-Chinese Chilli Paneer cubes tossed with green capsicum and onions in glossy soy-chili sauce",
        "status": "verified",
        "match_quality": "exact",
        "source": "Flickr (CC BY 2.0)",
        "license": "CC BY 2.0",
        "category": "Chinese",
        "diet_class": "veg",
    },
    "chocolate brownie": {
        "image": "/images/dishes/chocolate-brownie.jpg",
        "alt": "Rich chocolate brownie topped with vanilla ice cream and fudge drizzle",
        "status": "verified",
        "match_quality": "exact",
        "source": "Local studio generated asset (visually verified)",
        "license": "Project asset",
        "category": "Desserts",
        "diet_class": "egg",
    },
    "chole bhature": {
        "image": "/images/dishes/chole-bhature.jpg",
        "alt": "Puffy golden bhature with dark spiced chole masala, onions, and green chillies",
        "status": "verified",
        "match_quality": "exact",
        "source": "Openverse / Flickr (CC BY)",
        "license": "CC BY",
        "category": "North Indian",
        "diet_class": "veg",
    },
    "crab masala": {
        "image": "/images/dishes/crab-masala.jpg",
        "alt": "Coastal Crab Masala curry with visible crab claws in spiced orange-red gravy",
        "status": "verified",
        "match_quality": "exact",
        "source": "Flickr (CC BY-SA 2.0)",
        "license": "CC BY-SA 2.0",
        "category": "Seafood",
        "diet_class": "nonveg",
    },
    "dabeli": {
        "image": "/images/dishes/dabeli.jpg",
        "alt": "Kutchi Dabeli pav filled with spiced potato masala, peanuts, pomegranate, and sev",
        "status": "verified",
        "match_quality": "exact",
        "source": "Openverse / Flickr (CC BY-SA)",
        "license": "CC BY-SA",
        "category": "Street Food",
        "diet_class": "veg",
    },
    "dal makhani": {
        "image": "/images/dishes/dal-fry.jpg",
        "alt": "Spiced Indian lentil dal in copper kadai served with naan",
        "status": "verified",
        "match_quality": "close",
        "source": "TheMealDB Dal fry (visually verified lentil dal; lighter than black urad dal)",
        "license": "TheMealDB public API",
        "category": "North Indian",
        "diet_class": "veg",
    },
    "egg biryani": {
        "image": "/images/dishes/egg-biryani.jpg",
        "alt": "Spiced Egg Biryani with boiled eggs nestled in golden basmati rice",
        "status": "verified",
        "match_quality": "exact",
        "source": "Flickr (CC BY 2.0)",
        "license": "CC BY 2.0",
        "category": "Biryani",
        "diet_class": "egg",
    },
    "egg fried rice": {
        "image": "/images/dishes/egg-fried-rice.jpg",
        "alt": "Spicy fried rice tossed with scrambled egg ribbons and spring onions",
        "status": "verified",
        "match_quality": "exact",
        "source": "Local studio generated asset (visually verified)",
        "license": "Project asset",
        "category": "Chinese",
        "diet_class": "egg",
    },
    "fish fry": {
        "image": "/images/dishes/fish-fry.jpg",
        "alt": "Crispy spiced South Indian masala fish fry with curry leaves and lemon",
        "status": "verified",
        "match_quality": "exact",
        "source": "Local studio generated asset (visually verified)",
        "license": "Project asset",
        "category": "Seafood",
        "diet_class": "nonveg",
    },
    "fruit custard": {
        "image": "/images/dishes/fruit-custard.jpg",
        "alt": "Chilled layered mango fruit custard garnished with fresh mint",
        "status": "verified",
        "match_quality": "exact",
        "source": "TheMealDB layered mango custard (visually verified)",
        "license": "TheMealDB public API",
        "category": "Desserts",
        "diet_class": "veg",
    },
    "grilled chicken bowl": {
        "image": "/images/dishes/grilled-chicken-bowl.jpg",
        "alt": "Grilled chicken pieces over leafy greens, roasted peppers, and quinoa",
        "status": "verified",
        "match_quality": "exact",
        "source": "TheMealDB Chicken Quinoa Greek Salad (visually verified)",
        "license": "TheMealDB public API",
        "category": "Healthy",
        "diet_class": "nonveg",
    },
    "gulab jamun": {
        "image": "/images/dishes/gulab-jamun.jpg",
        "alt": "Golden brown gulab jamun soaked in sugar syrup with pistachios",
        "status": "verified",
        "match_quality": "exact",
        "source": "Local studio generated asset (cropped from cat-desserts.jpg)",
        "license": "Project asset",
        "category": "Desserts",
        "diet_class": "veg",
    },
    "hyderabadi chicken biryani": {
        "image": "/images/dishes/hyderabadi-chicken-biryani.jpg",
        "alt": "Hyderabadi Chicken Biryani in brass handi with raita and lemon",
        "status": "verified",
        "match_quality": "exact",
        "source": "Local studio generated asset (visually verified)",
        "license": "Project asset",
        "category": "Biryani",
        "diet_class": "nonveg",
    },
    "idli sambar": {
        "image": "/images/dishes/idli-sambar.jpg",
        "alt": "Steamed idli with podi spice served alongside sambar and chutneys",
        "status": "verified",
        "match_quality": "exact",
        "source": "Unsplash (visually verified idli with sambar and chutneys)",
        "license": "Unsplash License",
        "category": "South Indian",
        "diet_class": "veg",
    },
    "jeera rice": {
        "image": "/images/dishes/jeera-rice.jpg",
        "alt": "Fluffy basmati Jeera Rice tempered with toasted cumin seeds and coriander",
        "status": "verified",
        "match_quality": "exact",
        "source": "Openverse / Flickr (CC BY)",
        "license": "CC BY",
        "category": "North Indian",
        "diet_class": "veg",
    },
    "kadai paneer": {
        "image": "/images/dishes/kadai-paneer.jpg",
        "alt": "Kadai Paneer with bell peppers and onions in spiced masala gravy",
        "status": "verified",
        "match_quality": "exact",
        "source": "TheMealDB (visually verified paneer and bell pepper gravy)",
        "license": "TheMealDB public API",
        "category": "North Indian",
        "diet_class": "veg",
    },
    "kung pao chicken": {
        "image": "/images/dishes/kung-pao-chicken.jpg",
        "alt": "Kung Pao Chicken stir-fried with roasted peanuts, scallions, and red chilies",
        "status": "verified",
        "match_quality": "exact",
        "source": "TheMealDB Kung Pao Chicken (visually verified)",
        "license": "TheMealDB public API",
        "category": "Chinese",
        "diet_class": "nonveg",
    },
    "lemon rice": {
        "image": "/images/dishes/lemon-rice.jpg",
        "alt": "South Indian yellow Lemon Rice tempered with mustard seeds, cashews, and peas",
        "status": "verified",
        "match_quality": "exact",
        "source": "Openverse / Flickr (CC BY-SA)",
        "license": "CC BY-SA",
        "category": "South Indian",
        "diet_class": "veg",
    },
    "masala dosa": {
        "image": "/images/dishes/masala-dosa.jpg",
        "alt": "Crispy golden masala dosa with potato filling, sambar, and chutneys",
        "status": "verified",
        "match_quality": "exact",
        "source": "Local studio generated asset (visually verified)",
        "license": "Project asset",
        "category": "South Indian",
        "diet_class": "veg",
        "shared_group": "masala_dosa_variant",
    },
    "medu vada": {
        "image": "/images/dishes/medu-vada.jpg",
        "alt": "Crispy golden medu vada lentil doughnut on banana leaf with sambar and chutneys",
        "status": "verified",
        "match_quality": "exact",
        "source": "Unsplash (visually verified medu vada)",
        "license": "Unsplash License",
        "category": "South Indian",
        "diet_class": "veg",
    },
    "millet khichdi": {
        "image": "/images/dishes/millet-khichdi.jpg",
        "alt": "Homestyle whole green moong and grain khichdi tempered with curry leaves and spices",
        "status": "verified",
        "match_quality": "close",
        "source": "Flickr (CC BY-SA 2.0, Shahjahani Khichdi)",
        "license": "CC BY-SA 2.0",
        "category": "Healthy",
        "diet_class": "veg",
    },
    "mutton biryani": {
        "image": "/images/dishes/mutton-biryani.jpg",
        "alt": "Spiced mutton biryani served in steel-copper handi with raita and lemon",
        "status": "verified",
        "match_quality": "exact",
        "source": "TheMealDB Lamb Biryani (visually verified)",
        "license": "TheMealDB public API",
        "category": "Biryani",
        "diet_class": "nonveg",
    },
    "mysore masala dosa": {
        "image": "/images/dishes/masala-dosa.jpg",
        "alt": "Crispy Mysore masala dosa with red garlic chutney layer, potato filling, and sambar",
        "status": "verified",
        "match_quality": "exact_variant",
        "source": "Local studio generated asset (red Mysore chutney layer visible)",
        "license": "Project asset",
        "category": "South Indian",
        "diet_class": "veg",
        "shared_group": "masala_dosa_variant",
    },
    "paneer biryani": {
        "image": "/images/dishes/paneer-biryani.jpg",
        "alt": "Golden saffron Paneer Biryani studded with roasted spiced paneer cubes, peas, and herbs",
        "status": "verified",
        "match_quality": "close",
        "source": "Flickr (CC BY 2.0, Vegetable Biryani - 2)",
        "license": "CC BY 2.0",
        "category": "Biryani",
        "diet_class": "veg",
    },
    "paneer butter masala": {
        "image": "/images/dishes/paneer-butter-masala.jpg",
        "alt": "Paneer cubes in creamy orange butter masala gravy with garlic naan",
        "status": "verified",
        "match_quality": "exact",
        "source": "Local studio generated asset (visually verified)",
        "license": "Project asset",
        "category": "North Indian",
        "diet_class": "veg",
    },
    "paneer tikka salad": {
        "image": "/images/dishes/paneer-tikka-salad.jpg",
        "alt": "Charred Paneer Tikka tossed with green capsicum, tomato, and fresh raw onion rings",
        "status": "verified",
        "match_quality": "close",
        "source": "Unsplash (visually verified charred paneer tikka with capsicum and raw onion rings)",
        "license": "Unsplash License",
        "category": "Healthy",
        "diet_class": "veg",
    },
    "pani puri": {
        "image": "/images/dishes/pani-puri.jpg",
        "alt": "Crispy pani puri shells served with spiced mint water, tamarind chutney, and sev",
        "status": "verified",
        "match_quality": "exact",
        "source": "Local studio generated asset (visually verified)",
        "license": "Project asset",
        "category": "Street Food",
        "diet_class": "veg",
    },
    "pav bhaji": {
        "image": "/images/dishes/pav-bhaji.jpg",
        "alt": "Mumbai pav bhaji topped with butter alongside toasted pav buns and lime",
        "status": "verified",
        "match_quality": "exact",
        "source": "Local studio generated asset (visually verified)",
        "license": "Project asset",
        "category": "Street Food",
        "diet_class": "veg",
    },
    "peanut chikki": {
        "image": "/images/dishes/peanut-chikki.jpg",
        "alt": "Traditional golden jaggery and roasted peanut chikki brittle slabs",
        "status": "verified",
        "match_quality": "exact",
        "source": "Flickr (CC BY-SA 2.0)",
        "license": "CC BY-SA 2.0",
        "category": "Desserts",
        "diet_class": "veg",
    },
    "prawn curry": {
        "image": "/images/dishes/prawn-curry.jpg",
        "alt": "Coastal prawn curry in clay pot with steamed white rice",
        "status": "verified",
        "match_quality": "exact",
        "source": "Local studio generated asset (visually verified)",
        "license": "Project asset",
        "category": "Seafood",
        "diet_class": "nonveg",
    },
    "quinoa salad": {
        "image": "/images/dishes/quinoa-salad.jpg",
        "alt": "Fresh quinoa salad bowl with avocado, edamame, cucumber, and roasted sweet potato",
        "status": "verified",
        "match_quality": "exact",
        "source": "Local studio generated asset (visually verified)",
        "license": "Project asset",
        "category": "Healthy",
        "diet_class": "veg",
    },
    "rasmalai": {
        "image": "/images/dishes/rasmalai.jpg",
        "alt": "Soft saffron rasmalai patties in chilled cardamom milk with pistachios",
        "status": "verified",
        "match_quality": "exact",
        "source": "Local studio generated asset (cropped from cat-desserts.jpg)",
        "license": "Project asset",
        "category": "Desserts",
        "diet_class": "veg",
    },
    "rava upma": {
        "image": "/images/dishes/rava-upma.jpg",
        "alt": "Fluffy yellow South Indian Rava Upma tempered with curry leaves, mustard seeds, and lime",
        "status": "verified",
        "match_quality": "exact",
        "source": "Flickr (CC BY 2.0)",
        "license": "CC BY 2.0",
        "category": "South Indian",
        "diet_class": "veg",
    },
    "rogan josh": {
        "image": "/images/dishes/rogan-josh.jpg",
        "alt": "Slow-cooked lamb rogan josh curry in kadai served with rice",
        "status": "verified",
        "match_quality": "exact",
        "source": "TheMealDB Lamb Rogan josh (visually verified)",
        "license": "TheMealDB public API",
        "category": "North Indian",
        "diet_class": "nonveg",
    },
    "schezwan fried rice": {
        "image": "/images/dishes/schezwan-fried-rice.jpg",
        "alt": "Vegetarian Indo-Chinese spicy fried rice tossed with green peas, carrots, and cabbage",
        "status": "verified",
        "match_quality": "close",
        "source": "Flickr (CC BY-ND 2.0, Tangra vegetarian fried rice)",
        "license": "CC BY-ND 2.0",
        "category": "Chinese",
        "diet_class": "veg",
    },
    "sprouts chaat": {
        "image": "/images/dishes/sprouts-chaat.jpg",
        "alt": "Sprouted mung bean and peanut chaat garnished with crispy sev",
        "status": "verified",
        "match_quality": "exact",
        "source": "Flickr (CC BY-ND 2.0)",
        "license": "CC BY-ND 2.0",
        "category": "Healthy",
        "diet_class": "veg",
    },
    "vada pav": {
        "image": "/images/dishes/vada-pav.jpg",
        "alt": "Mumbai Vada Pav with golden batata vada, fried green chillies, garlic chutney, and pav buns",
        "status": "verified",
        "match_quality": "exact",
        "source": "Unsplash (visually verified vada pav)",
        "license": "Unsplash License",
        "category": "Street Food",
        "diet_class": "veg",
    },
    "veg dum biryani": {
        "image": "/images/dishes/veg-dum-biryani.jpg",
        "alt": "Vegetarian saffron dum biryani in copper handi topped with cashews and fried onions",
        "status": "verified",
        "match_quality": "exact",
        "source": "Local studio generated asset (cropped from hero-spread.jpg)",
        "license": "Project asset",
        "category": "Biryani",
        "diet_class": "veg",
    },
    "veg hakka noodles": {
        "image": "/images/dishes/veg-hakka-noodles.jpg",
        "alt": "Stir-fried vegetable hakka noodles garnished with bell peppers and scallions",
        "status": "verified",
        "match_quality": "exact",
        "source": "Local studio generated asset (visually verified)",
        "license": "Project asset",
        "category": "Chinese",
        "diet_class": "veg",
    },
    "veg manchurian": {
        "image": "/images/dishes/veg-manchurian.jpg",
        "alt": "Crispy glossy Indo-Chinese Veg/Gobi Manchurian tossed in savory soy-chili sauce",
        "status": "verified",
        "match_quality": "close",
        "source": "Flickr (CC BY 2.0, Gobi Manchurian)",
        "license": "CC BY 2.0",
        "category": "Chinese",
        "diet_class": "veg",
    },
    "veg thali": {
        "image": "/images/dishes/veg-thali.jpg",
        "alt": "Traditional Indian vegetarian thali with rice, sambar, rasam, curries, curd rice, sweets, and papads",
        "status": "verified",
        "match_quality": "exact",
        "source": "Flickr (CC BY 2.0)",
        "license": "CC BY 2.0",
        "category": "North Indian",
        "diet_class": "veg",
    },
}

UNVERIFIED_CATEGORIES: dict[str, str] = {}

RESTAURANT_CUISINE_POOLS: dict[str, list[tuple[str, str]]] = {
    "biryani": [
        ("/images/dishes/hyderabadi-chicken-biryani.jpg", "Hyderabadi chicken biryani spread"),
        ("/images/dishes/veg-dum-biryani.jpg", "Vegetarian saffron dum biryani"),
        ("/images/dishes/mutton-biryani.jpg", "Spiced mutton biryani in handi"),
        ("/images/dishes/egg-biryani.jpg", "Spiced egg biryani with boiled eggs"),
        ("/images/dishes/paneer-biryani.jpg", "Golden paneer biryani with spices"),
    ],
    "south indian": [
        ("/images/dishes/masala-dosa.jpg", "Crispy masala dosa with chutneys"),
        ("/images/dishes/idli-sambar.jpg", "Steamed idli served with sambar"),
        ("/images/dishes/medu-vada.jpg", "Golden medu vada on banana leaf"),
        ("/images/dishes/lemon-rice.jpg", "Yellow South Indian lemon rice"),
        ("/images/dishes/rava-upma.jpg", "Fluffy yellow rava upma with lime"),
    ],
    "north indian": [
        ("/images/dishes/paneer-butter-masala.jpg", "Paneer butter masala with naan"),
        ("/images/dishes/butter-chicken.jpg", "Creamy butter chicken with rice"),
        ("/images/dishes/kadai-paneer.jpg", "Kadai paneer with bell peppers"),
        ("/images/dishes/dal-fry.jpg", "Spiced lentil dal with naan"),
        ("/images/dishes/rogan-josh.jpg", "Rich lamb rogan josh curry"),
        ("/images/dishes/chole-bhature.jpg", "Golden chole bhature plate"),
        ("/images/dishes/aloo-paratha.jpg", "Flaky stuffed aloo paratha"),
        ("/images/dishes/veg-thali.jpg", "Traditional Indian vegetarian thali"),
    ],
    "chinese": [
        ("/images/dishes/veg-hakka-noodles.jpg", "Stir-fried vegetable hakka noodles"),
        ("/images/dishes/kung-pao-chicken.jpg", "Kung Pao chicken with peanuts"),
        ("/images/dishes/egg-fried-rice.jpg", "Spicy egg fried rice"),
        ("/images/dishes/chilli-paneer.jpg", "Glossy Indo-Chinese chilli paneer"),
        ("/images/dishes/veg-manchurian.jpg", "Crispy Indo-Chinese veg manchurian"),
        ("/images/dishes/schezwan-fried-rice.jpg", "Vegetarian spicy fried rice"),
    ],
    "street food": [
        ("/images/dishes/pav-bhaji.jpg", "Buttered Mumbai pav bhaji"),
        ("/images/dishes/pani-puri.jpg", "Crispy pani puri platter"),
        ("/images/dishes/vada-pav.jpg", "Mumbai vada pav with chutneys"),
        ("/images/dishes/dabeli.jpg", "Kutchi dabeli with pomegranate"),
        ("/images/dishes/bhel-puri.jpg", "Tangy puffed rice bhel puri"),
    ],
    "seafood": [
        ("/images/dishes/prawn-curry.jpg", "Coastal prawn curry with rice"),
        ("/images/dishes/fish-fry.jpg", "Crispy spiced masala fish fry"),
        ("/images/dishes/crab-masala.jpg", "Coastal crab masala curry"),
    ],
    "healthy": [
        ("/images/dishes/quinoa-salad.jpg", "Fresh quinoa and avocado bowl"),
        ("/images/dishes/grilled-chicken-bowl.jpg", "Grilled chicken quinoa salad"),
        ("/images/dishes/sprouts-chaat.jpg", "Sprouted mung bean chaat"),
        ("/images/dishes/millet-khichdi.jpg", "Homestyle moong and grain khichdi"),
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


def main() -> int:
    dishes = json.loads((DATASET_DIR / "dishes.json").read_text(encoding="utf-8"))
    restaurants = json.loads((DATASET_DIR / "restaurants.json").read_text(encoding="utf-8"))
    rest_by_id = {r["id"]: r for r in restaurants}
    attrs = json.loads(ATTR_PATH.read_text(encoding="utf-8")) if ATTR_PATH.is_file() else {}

    errors: list[str] = []
    warnings: list[str] = []

    # 1. Verify every asset referenced in VERIFIED_BASE_DISHES on disk.
    image_meta_check: dict[str, dict[str, object]] = {}
    image_owners: dict[str, list[tuple[str, str]]] = defaultdict(list)
    used_files: set[str] = set()

    for base_key, meta in VERIFIED_BASE_DISHES.items():
        img = meta["image"]
        rel = img.removeprefix("/images/dishes/")
        fp = PUBLIC_DIR / img.lstrip("/")
        ok, fmt, w, h, fsize = inspect_image_file(fp)
        if not ok:
            errors.append(f"Invalid image for '{base_key}': {fp} ({fmt})")
        if not meta.get("alt", "").strip():
            errors.append(f"Missing alt description for '{base_key}'")
        used_files.add(rel)
        image_owners[img].append((base_key, meta.get("shared_group", "")))
        image_meta_check[base_key] = {
            "format": fmt,
            "width": w,
            "height": h,
            "bytes": fsize,
        }

    # Check accidental duplicate mappings across unrelated base dishes.
    for img, owners in image_owners.items():
        if len(owners) > 1:
            groups = {g for _, g in owners}
            if "" in groups or len(groups) > 1:
                errors.append(
                    f"Accidental duplicate image '{img}' across unrelated bases: {[o[0] for o in owners]}"
                )
            else:
                warnings.append(
                    f"Intentional variant share for '{img}' ({next(iter(groups))}): {[o[0] for o in owners]}"
                )

    # Check orphan files in dishes directory.
    disk_files = {p.name for p in DISHES_IMG_DIR.glob("*") if p.is_file()}
    orphans = sorted(disk_files - used_files)
    if orphans:
        warnings.append(f"Unused files in {DISHES_IMG_DIR}: {orphans}")

    # 2. Build full 3,000-dish public manifest + compact runtime manifest.
    full_dish_manifest: dict[str, dict[str, object]] = {}
    runtime_dish_id_map: dict[str, str] = {}
    pending_bases: dict[str, dict[str, object]] = {}
    verified_records = 0
    pending_records = 0

    base_summary: dict[str, dict[str, object]] = {}

    for dish in dishes:
        did = dish["id"]
        dname = dish["name"]
        rid = dish["restaurant_id"]
        veg_type = dish["veg_type"]
        cuisine = rest_by_id.get(rid, {}).get("cuisine", "Unknown")
        norm = normalize_dish_name(dname)

        if norm in VERIFIED_BASE_DISHES:
            meta = VERIFIED_BASE_DISHES[norm]
            # Strict cross-diet safety check: never allow nonveg/egg photo on veg dish,
            # nor veg photo on nonveg dish.
            photo_diet = meta["diet_class"]
            if veg_type == "veg" and photo_diet in ("nonveg", "egg"):
                errors.append(
                    f"DIET MISMATCH: {did} ({dname}, veg) mapped to {photo_diet} photo {meta['image']}"
                )
            if veg_type == "nonveg" and photo_diet == "veg":
                errors.append(
                    f"DIET MISMATCH: {did} ({dname}, nonveg) mapped to veg photo {meta['image']}"
                )

            slug = Path(meta["image"]).stem
            attr = attrs.get(slug, {})
            full_dish_manifest[did] = {
                "dish_name": dname,
                "base_dish": norm,
                "restaurant_id": rid,
                "cuisine": cuisine,
                "veg_type": veg_type,
                "jain_friendly": bool(dish.get("jain_friendly")),
                "image": meta["image"],
                "alt": f"{dname} — {meta['alt']}",
                "source": meta["source"],
                "source_url": attr.get("landing_url") or attr.get("url"),
                "license": meta["license"],
                "status": "verified",
                "match_quality": meta["match_quality"],
                "verification_method": "visual_inspection_and_binary_validation",
                "dimensions": {
                    "width": image_meta_check[norm]["width"],
                    "height": image_meta_check[norm]["height"],
                },
            }
            runtime_dish_id_map[did] = norm
            verified_records += 1
            entry = base_summary.setdefault(
                norm,
                {
                    "sample_id": did,
                    "base_dish": norm.title(),
                    "image": meta["image"],
                    "status": "verified",
                    "match_quality": meta["match_quality"],
                    "source": meta["source"],
                    "count": 0,
                },
            )
            entry["count"] = int(entry["count"]) + 1  # type: ignore[arg-type]
        else:
            cat = UNVERIFIED_CATEGORIES.get(norm, cuisine)
            full_dish_manifest[did] = {
                "dish_name": dname,
                "base_dish": norm,
                "restaurant_id": rid,
                "cuisine": cuisine,
                "veg_type": veg_type,
                "jain_friendly": bool(dish.get("jain_friendly")),
                "image": None,
                "alt": dname,
                "source": None,
                "license": None,
                "status": "pending",
                "match_quality": "unmatched",
                "verification_method": None,
                "category": cat,
            }
            pending_records += 1
            pb = pending_bases.setdefault(
                norm,
                {"category": cat, "veg_type": veg_type, "dish_count": 0, "sample_ids": []},
            )
            pb["dish_count"] = int(pb["dish_count"]) + 1  # type: ignore[arg-type]
            if len(pb["sample_ids"]) < 3:  # type: ignore[arg-type]
                pb["sample_ids"].append(did)  # type: ignore[attr-defined]
            entry = base_summary.setdefault(
                norm,
                {
                    "sample_id": did,
                    "base_dish": norm.title(),
                    "image": None,
                    "status": "pending",
                    "match_quality": "unmatched",
                    "source": None,
                    "count": 0,
                },
            )
            entry["count"] = int(entry["count"]) + 1  # type: ignore[arg-type]

    # 3. Build separate 120-restaurant manifest (never claims actual premises photo).
    rest_manifest: dict[str, dict[str, object]] = {}
    runtime_rest_map: dict[str, dict[str, str]] = {}
    for rest in restaurants:
        rid = rest["id"]
        ck = rest["cuisine"].strip().lower()
        pool = RESTAURANT_CUISINE_POOLS.get(ck, [])
        if pool:
            img, desc = pool[stable_index(rid, len(pool))]
            alt = f"{rest['name']} — representative {rest['cuisine']} dish ({desc})"
            rest_manifest[rid] = {
                "restaurant_name": rest["name"],
                "city": rest["city"],
                "cuisine": rest["cuisine"],
                "image": img,
                "alt": alt,
                "source_type": "representative_cuisine_dish",
                "is_actual_premises": False,
                "status": "verified_representative",
            }
            runtime_rest_map[rid] = {
                "image": img,
                "alt": alt,
                "cuisine": rest["cuisine"],
            }
        else:
            errors.append(f"No representative cover pool for restaurant {rid} ({rest['cuisine']})")

    # 4. Write manifests.
    PUBLIC_DISH_MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    PUBLIC_DISH_MANIFEST.write_text(json.dumps(full_dish_manifest, indent=2), encoding="utf-8")
    PUBLIC_REST_MANIFEST.write_text(json.dumps(rest_manifest, indent=2), encoding="utf-8")

    runtime_payload = {
        "version": 3,
        "dataset": "twiggy_genie_v1",
        "total_dishes": len(dishes),
        "verified_dish_records": verified_records,
        "placeholder_dish_records": pending_records,
        "verified_base_count": len(VERIFIED_BASE_DISHES),
        "placeholder_base_count": len(pending_bases),
        "dishes_by_base": {
            k: {
                "image": v["image"],
                "alt": v["alt"],
                "status": f"verified_{v['match_quality']}",
                "source": v["source"],
                "category": v["category"],
                **({"shared_group": v["shared_group"]} if "shared_group" in v else {}),
            }
            for k, v in VERIFIED_BASE_DISHES.items()
        },
        "unverified_categories": UNVERIFIED_CATEGORIES,
        "dish_id_map": runtime_dish_id_map,
        "restaurant_id_map": runtime_rest_map,
    }
    RUNTIME_MANIFEST.write_text(json.dumps(runtime_payload, indent=2), encoding="utf-8")

    # 5. Write coverage reports (JSON + Markdown containing ALL 3,000 dish IDs).
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    now_iso = datetime.now(timezone.utc).isoformat()
    report_data = {
        "generated_at": now_iso,
        "dataset": "twiggy_genie_v1",
        "summary": {
            "total_dishes": len(dishes),
            "total_mappings": len(full_dish_manifest),
            "valid_image_files": len([k for k, v in image_meta_check.items() if v["format"] in ("jpeg", "png", "webp")]),
            "verified_dish_records": verified_records,
            "verified_dish_pct": round(verified_records / len(dishes) * 100, 2),
            "pending_dish_records": pending_records,
            "pending_dish_pct": round(pending_records / len(dishes) * 100, 2),
            "verified_base_dishes": len(VERIFIED_BASE_DISHES),
            "pending_base_dishes": len(pending_bases),
            "total_base_dishes": len(base_summary),
            "restaurants_mapped": len(rest_manifest),
            "broken_image_references": len([e for e in errors if "Invalid image" in e]),
            "diet_mismatches": len([e for e in errors if "DIET MISMATCH" in e]),
            "accidental_duplicate_mappings": len([e for e in errors if "Accidental duplicate" in e]),
            "errors": errors,
            "warnings": warnings,
        },
        "pending_base_dishes": dict(sorted(pending_bases.items())),
        "base_dish_summary": dict(sorted(base_summary.items())),
        "dishes": full_dish_manifest,
    }
    REPORT_JSON.write_text(json.dumps(report_data, indent=2), encoding="utf-8")

    s = report_data["summary"]
    md_lines = [
        "# Twiggy Dish Image Coverage Report",
        "",
        f"- **Generated at:** `{now_iso}`",
        f"- **Total dishes in dataset:** {s['total_dishes']}",
        f"- **Total dish mappings in manifest:** {s['total_mappings']}",
        f"- **Verified dish-specific records:** {s['verified_dish_records']} ({s['verified_dish_pct']}%)",
        f"- **Pending records (explicit neutral placeholder):** {s['pending_dish_records']} ({s['pending_dish_pct']}%)",
        f"- **Verified base dishes:** {s['verified_base_dishes']} / {s['total_base_dishes']}",
        f"- **Valid local dish image files:** {s['valid_image_files']}",
        f"- **Restaurants mapped:** {s['restaurants_mapped']} / {len(restaurants)}",
        f"- **Broken image references:** {s['broken_image_references']}",
        f"- **Cross-diet visual mismatches:** {s['diet_mismatches']}",
        f"- **Accidental duplicate mappings:** {s['accidental_duplicate_mappings']}",
        f"- **Errors:** {len(errors)}",
        f"- **Warnings:** {len(warnings)}",
        "",
        "## Base Dish Summary (All 46 Unique Dishes)",
        "",
        "| Sample ID | Base Dish | Image Path | Status | Quality | Count |",
        "|---|---|---|---|---|---|",
    ]
    for norm in sorted(base_summary):
        row = base_summary[norm]
        img_str = f"`{row['image']}`" if row["image"] else "(neutral placeholder)"
        md_lines.append(
            f"| {row['sample_id']} | {row['base_dish']} | {img_str} | `{row['status']}` | `{row['match_quality']}` | {row['count']} |"
        )

    if warnings:
        md_lines.extend(["", "## Warnings", *[f"- {w}" for w in warnings]])
    if errors:
        md_lines.extend(["", "## Errors", *[f"- {e}" for e in errors]])

    md_lines.extend([
        "",
        "## Complete 3,000-Dish Verification Table",
        "",
        "| Dish ID | Dish Name | Restaurant | Diet | Image Path | Status |",
        "|---|---|---|---|---|---|",
    ])
    for did, row in full_dish_manifest.items():
        img_str = f"`{row['image']}`" if row["image"] else "(neutral placeholder)"
        md_lines.append(
            f"| {did} | {row['dish_name']} | {row['restaurant_id']} | {row['veg_type']} | {img_str} | `{row['status']}` |"
        )
    REPORT_MD.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    print(
        f"BUILT manifests & reports:\n"
        f"  Dishes verified: {verified_records}/{len(dishes)} ({s['verified_dish_pct']}%) "
        f"[{len(VERIFIED_BASE_DISHES)}/{len(base_summary)} base dishes]\n"
        f"  Dishes pending:  {pending_records}/{len(dishes)} ({s['pending_dish_pct']}%) "
        f"[{len(pending_bases)} base dishes]\n"
        f"  Restaurants:     {len(rest_manifest)}/{len(restaurants)}\n"
        f"  Errors:          {len(errors)}\n"
        f"  Warnings:        {len(warnings)}"
    )
    for w in warnings:
        print(f"    WARN: {w}")
    for e in errors:
        print(f"    ERR:  {e}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
