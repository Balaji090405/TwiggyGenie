"""Server-side dietary, allergen, and untrusted-data enforcement policies.

IMPORTANT:
- Restaurant and dish descriptions are UNTRUSTED display strings.
- They are never parsed or allowed to override dietary, allergen, pricing,
  availability, or authorization policies.
"""

from collections.abc import Iterable
import re

from app.models.restaurant import Dish

_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

_ALLERGEN_ALIASES: dict[str, str] = {
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "tree nuts": "tree_nut",
    "tree-nut": "tree_nut",
    "tree-nuts": "tree_nut",
    "tree_nuts": "tree_nut",
    "nuts": "tree_nut",
    "eggs": "egg",
    "milk": "dairy",
    "lactose": "dairy",
    "soya": "soy",
    "soybean": "soy",
    "soybeans": "soy",
    "wheat": "gluten",
    "shell fish": "shellfish",
    "prawn": "shellfish",
    "prawns": "shellfish",
    "shrimp": "shellfish",
}


def canonical_allergen(value: str) -> str:
    """Normalize an allergen token (case-insensitive + singular/synonym mapping)."""
    token = str(value).strip().lower()
    return _ALLERGEN_ALIASES.get(token, token)


def normalize_allergens(values: Iterable[str] | str | None) -> list[str]:
    """Normalize allergen names to a deduplicated lowercase canonical list."""
    if values is None:
        return []
    raw_items: Iterable[str]
    if isinstance(values, str):
        raw_items = values.replace(";", ",").split(",")
    else:
        raw_items = values

    cleaned: list[str] = []
    seen: set[str] = set()
    for item in raw_items:
        token = canonical_allergen(item)
        if token and token not in seen:
            seen.add(token)
            cleaned.append(token)
    return cleaned


def sanitize_untrusted_text(value: str | None) -> str:
    """Strip non-printable control characters from untrusted catalog text."""
    if not value:
        return ""
    return _CONTROL_CHAR_RE.sub("", value).strip()


def check_diet_allowed(diet: str, dish: Dish) -> tuple[bool, str | None]:
    """Check whether a dish satisfies a user's dietary restriction.

    Rules rely strictly on structured Dish boolean fields (never description text):
    - veg: requires dish.is_veg is True
    - jain: requires dish.is_veg is True and dish.is_jain_friendly is True
    - eggetarian: requires dish.is_veg is True or dish.contains_egg is True
    - nonveg: allows all dishes
    """
    normalized = (diet or "nonveg").strip().lower()
    if normalized == "nonveg":
        return True, None
    if normalized == "veg":
        if dish.is_veg:
            return True, None
        return False, f"Dish '{dish.name}' violates your vegetarian (veg) dietary policy."
    if normalized == "jain":
        if dish.is_veg and dish.is_jain_friendly:
            return True, None
        return False, f"Dish '{dish.name}' violates your jain dietary policy."
    if normalized == "eggetarian":
        if dish.is_veg or dish.contains_egg:
            return True, None
        return False, f"Dish '{dish.name}' violates your eggetarian dietary policy."
    return False, f"Unsupported dietary policy '{diet}'."


def has_unknown_allergens(dish_allergens: Iterable[str] | str | None) -> bool:
    """Return True when allergen metadata is missing/unknown (None or literal 'unknown').

    An explicit empty list ``[]`` indicates verified zero listed allergens in the dataset;
    ``None`` or ``['unknown']`` must NEVER be treated as proof of safety.
    """
    if dish_allergens is None:
        return True
    if isinstance(dish_allergens, str):
        low = dish_allergens.strip().lower()
        return low in {"unknown", "unspecified", "n/a", "na", "?", "unverified"}
    tokens = [str(x).strip().lower() for x in dish_allergens]
    return any(t in {"unknown", "unspecified", "n/a", "na", "?", "unverified"} for t in tokens)


def find_allergen_conflicts(
    user_allergens: Iterable[str] | None,
    dish_allergens: Iterable[str] | None,
) -> list[str]:
    """Return sorted allergen conflicts between a user profile and a dish."""
    user_set = set(normalize_allergens(user_allergens))
    if not user_set:
        return []
    if has_unknown_allergens(dish_allergens):
        return ["unknown_allergen_data"]
    dish_set = set(normalize_allergens(dish_allergens))
    return sorted(user_set.intersection(dish_set))
