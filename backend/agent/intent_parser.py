"""Natural-language (English + Hinglish) intent & constraint parser for Twiggy Genie."""

from dataclasses import dataclass, field
import re

from app.security.policy import normalize_allergens

KNOWN_CITIES = ("bengaluru", "bangalore", "mumbai", "delhi", "hyderabad", "chennai", "pune")
KNOWN_CUISINES = (
    "south indian",
    "north indian",
    "chinese",
    "biryani",
    "street food",
    "healthy",
    "desserts",
    "seafood",
)

ALLERGEN_KEYWORDS: dict[str, str] = {
    "peanut": "peanut",
    "peanuts": "peanut",
    "moongfali": "peanut",
    "mungfali": "peanut",
    "groundnut": "peanut",
    "shellfish": "shellfish",
    "prawn": "shellfish",
    "prawns": "shellfish",
    "jhinga": "shellfish",
    "shrimp": "shellfish",
    "crab": "shellfish",
    "lobster": "shellfish",
    "dairy": "dairy",
    "milk": "dairy",
    "doodh": "dairy",
    "cheese": "dairy",
    "paneer": "dairy",
    "gluten": "gluten",
    "wheat": "gluten",
    "gehu": "gluten",
    "soy": "soy",
    "soya": "soy",
    "tree nut": "tree_nut",
    "tree nuts": "tree_nut",
    "tree_nut": "tree_nut",
    "almond": "tree_nut",
    "badam": "tree_nut",
    "cashew": "tree_nut",
    "kaju": "tree_nut",
    "walnut": "tree_nut",
    "egg": "egg",
    "eggs": "egg",
    "anda": "egg",
}

NONVEG_KEYWORDS = (
    "chicken", "murgh", "mutton", "lamb", "beef", "pork", "fish", "machli",
    "prawn", "prawns", "jhinga", "shrimp", "crab", "seafood", "lobster",
)
EGG_KEYWORDS = ("egg", "eggs", "omelette", "omelet", "anda", "ande")
DAIRY_DISH_KEYWORDS = ("paneer", "cheese", "butter", "cream", "malai", "kheer", "gulab", "lassi", "curd", "milk", "dahi")
GLUTEN_DISH_KEYWORDS = ("roti", "naan", "paratha", "noodle", "pasta", "bread", "bun", "puff", "samosa", "kulcha", "pizza")

ORDINAL_MAP = {
    "first": 0,
    "1st": 0,
    "pehla": 0,
    "pehli": 0,
    "one": 0,
    "second": 1,
    "2nd": 1,
    "doosra": 1,
    "dusra": 1,
    "doosri": 1,
    "third": 2,
    "3rd": 2,
    "teesra": 2,
    "tisra": 2,
    "fourth": 3,
    "4th": 3,
    "fifth": 4,
    "5th": 4,
}

HINGLISH_QTY_WORDS: dict[str, int] = {
    "ek": 1,
    "one": 1,
    "do": 2,
    "two": 2,
    "teen": 3,
    "three": 3,
    "char": 4,
    "chaar": 4,
    "four": 4,
    "paanch": 5,
    "panch": 5,
    "five": 5,
}

HINGLISH_MARKERS = (
    "mujhe", "chahiye", "rupaye", "rupees", "andar", "karo", "karde", "kar do",
    "mat ", "bina", "mera", "meri", "kaha", "aaya", "thoda", "kam spicy",
    "dikhao", "batao", "haan", "nahi", "pehla", "doosra", "dusra",
)


@dataclass
class ParsedIntent:
    action: str  # search | clarify | add_item | update_qty | remove_item | view_cart | preview_order | confirm_order | decline_order | track_order | track_latest | cancel_order | usual_order
    raw_text: str
    language: str = "en"  # "en" | "hinglish"
    city: str | None = None
    cuisine: str | None = None
    diet_override: str | None = None
    is_veg: bool | None = None
    is_jain_friendly: bool | None = None
    spicy: bool = False
    mild: bool = False
    cheaper: bool = False
    max_price: float | None = None
    max_eta: int | None = None
    excluded_allergens: list[str] = field(default_factory=list)
    requested_dish_query: str | None = None
    dish_external_id: str | None = None
    restaurant_name_query: str | None = None
    restaurant_external_id: str | None = None
    quantity: int = 1
    selection_index: int | None = None
    order_id: int | None = None
    delivery_instructions: str | None = None
    explicit_confirm: bool = False
    high_value_confirm: bool = False


def detect_hinglish(low: str) -> bool:
    """Detect common Romanized Hindi-English ordering expressions."""
    return any(marker in low for marker in HINGLISH_MARKERS)


def parse_user_intent(
    text: str,
    *,
    has_pending_confirmation: bool = False,
    has_recommendations: bool = False,
    high_value_prompted: bool = False,
) -> ParsedIntent:
    """Parse English and Hinglish natural-language requests without trusting external text."""
    cleaned = text.strip()
    low = cleaned.lower()
    lang = "hinglish" if detect_hinglish(low) else "en"
    intent = ParsedIntent(action="search", raw_text=cleaned, language=lang)

    # Explicit confirmation / cancellation of a pending order preview
    if has_pending_confirmation:
        if re.search(
            r"\b(no|nahi|mat|cancel|stop|don't|do not|abort|nevermind|never mind|rehne do)\b",
            low,
        ):
            intent.action = "decline_order"
            return intent
        if re.search(
            r"\b(yes|haan|han|theek hai|confirm|confirmed|place the order|place order|go ahead|approve|proceed|order it now|ok place|sure place|kar do|order place karo)\b",
            low,
        ):
            intent.action = "confirm_order"
            intent.explicit_confirm = True
            if not high_value_prompted or re.search(
                r"\b(yes|haan|confirm|approve|proceed|above|2000|high value|sure|go ahead|place|kar do)\b",
                low,
            ):
                intent.high_value_confirm = True
            return intent

    # Usual / preference-memory reorder ("your usual from Meghana's?", "mera usual")
    if re.search(r"\b(my usual|your usual|the usual|mera usual|same as last time|reorder)\b", low):
        intent.action = "usual_order"
        rest_match = re.search(r"\bfrom\s+([A-Za-z0-9\s&']+?)(?:\?|\.|,|$)", cleaned, flags=re.IGNORECASE)
        if rest_match:
            intent.restaurant_name_query = rest_match.group(1).strip()
        return intent

    # Follow-up: Make it two / update quantity ("make it 2", "make it two", "do kar do")
    make_qty = re.search(
        r"\b(?:make it|change (?:qty|quantity) to|set (?:qty|quantity) to)\s+(\d{1,2}|one|two|three|four|five|ek|do|teen|char|paanch)\b",
        low,
    )
    if make_qty:
        tok = make_qty.group(1)
        intent.action = "update_qty"
        intent.quantity = int(tok) if tok.isdigit() else HINGLISH_QTY_WORDS.get(tok, 2)
        return intent

    # Follow-up: Remove item from cart ("remove the first item", "delete second item", "pehla hatao")
    if re.search(r"\b(remove|delete|hatao|hata do|nikal do)\b", low) and not re.search(r"\b(peanut|peanuts|dairy|gluten|soy|egg)\b", low):
        intent.action = "remove_item"
        idx_num = re.search(r"(?:item|dish|#)\s*(\d)", low)
        if idx_num:
            intent.selection_index = int(idx_num.group(1)) - 1
        else:
            intent.selection_index = 0
            for word, idx in ORDINAL_MAP.items():
                if re.search(rf"\b{word}\b", low):
                    intent.selection_index = idx
                    break
        return intent

    # Track order (English + Hinglish: "mera order kaha tak aaya?", "track my order")
    track_match = re.search(r"\b(track|status|where is)\b.*?(?:order\s*#?\s*)(\d+)", low)
    if track_match:
        intent.action = "track_order"
        intent.order_id = int(track_match.group(2))
        return intent
    if re.search(
        r"\b(track my order|order status|where is my order|mera order kaha|order kaha tak|order kahan)\b",
        low,
    ):
        intent.action = "track_latest"
        return intent

    cancel_match = re.search(r"\bcancel\b.*?(?:order\s*#?\s*)(\d+)", low)
    if cancel_match:
        intent.action = "cancel_order"
        intent.order_id = int(cancel_match.group(1))
        return intent

    # View cart (English + Hinglish)
    if re.search(
        r"\b(view|show|open|check)\s+(my\s+)?cart\b|\b(mera\s+)?cart\s+dikhao\b",
        low,
    ) or low in {"cart", "my cart", "mera cart"}:
        intent.action = "view_cart"
        return intent

    # Trigger preview / checkout (English + Hinglish)
    if re.fullmatch(
        r"(order it|checkout|check out|buy it|place it|place order|place my order|confirm my order|complete my order|finalize my order|preview order|preview|confirm order|order now|proceed to checkout|order kar do|order karde|order lagao)[.!]?",
        low,
    ):
        intent.action = "preview_order"
        return intent

    # Explicit external IDs
    rest_id_match = re.search(r"\b(R\d{3,4})\b", cleaned, flags=re.IGNORECASE)
    if rest_id_match:
        intent.restaurant_external_id = rest_id_match.group(1).upper()

    dish_id_match = re.search(r"\b(D\d{4,5})\b", cleaned, flags=re.IGNORECASE)
    if dish_id_match:
        intent.dish_external_id = dish_id_match.group(1).upper()

    # City
    for city in KNOWN_CITIES:
        if re.search(rf"\b{re.escape(city)}\b", low):
            intent.city = "Bengaluru" if city == "bangalore" else city.title()
            break

    # Cuisine
    for cuisine in KNOWN_CUISINES:
        if cuisine in low:
            intent.cuisine = cuisine.title()
            break

    # Diet
    if re.search(r"\bjain\b", low):
        intent.diet_override = "jain"
        intent.is_veg = True
        intent.is_jain_friendly = True
    elif re.search(r"\b(vegetarian|pure veg|veg)\b", low) and not re.search(r"\bnon[\s-]?veg\b", low):
        intent.diet_override = "veg"
        intent.is_veg = True
    elif re.search(r"\beggetarian\b", low):
        intent.diet_override = "eggetarian"

    # Spice (English + Hinglish)
    if re.search(r"\b(less spicy|kam spicy|not spicy|mild|light|halka|thoda kam spicy)\b", low):
        intent.mild = True
    elif re.search(r"\b(spicy|teekha|tikha|hot|fiery|mirchi|masaledar)\b", low):
        intent.spicy = True

    # Follow-up: cheaper
    if re.search(r"\b(cheaper|sasta|saste|less expensive|lower price|affordable)\b", low):
        intent.cheaper = True

    # Price constraint (English + Hinglish: "300 rupaye ke andar", "under ₹300")
    price_match = re.search(
        r"(?:under|below|less than|max(?:imum)?|within|budget(?:\s+of)?)\s*(?:₹|rs\.?|inr)?\s*(\d{2,5})",
        low,
    )
    if not price_match:
        price_match = re.search(
            r"(\d{2,5})\s*(?:rupaye|rupees|rs\.?|₹|inr)?\s*(?:ke\s+andar|tak|mein|under)",
            low,
        )
    if price_match:
        intent.max_price = float(price_match.group(1))

    # ETA constraint
    eta_match = re.search(
        r"(?:within|under|in|less than|max)\s*(\d{1,3})\s*(?:min|mins|minutes|minute)",
        low,
    )
    if not eta_match:
        eta_match = re.search(r"(\d{1,3})\s*(?:min|mins|minutes|minute)\s*(?:mein|ke\s+andar)", low)
    if eta_match:
        intent.max_eta = int(eta_match.group(1))

    # Explicit exclusions (English + Hinglish: "peanuts mat add karna", "bina dairy")
    for match in re.finditer(r"(?:no|without|bina|avoid|allergic to|free of)\s+([a-z_]+(?:\s+nut[s]?)?)", low):
        phrase = match.group(1).strip()
        if phrase in ALLERGEN_KEYWORDS:
            intent.excluded_allergens.append(ALLERGEN_KEYWORDS[phrase])
    for match in re.finditer(r"([a-z_]+(?:\s+nut[s]?)?)\s+(?:mat|nahi|nahin)\s*(?:add|dalna|daalna|rakhna|chahiye|karna)?", low):
        phrase = match.group(1).strip()
        if phrase in ALLERGEN_KEYWORDS:
            intent.excluded_allergens.append(ALLERGEN_KEYWORDS[phrase])
    for match in re.finditer(r"([a-z_]+)[\s-]+free\b", low):
        phrase = match.group(1).strip()
        if phrase in ALLERGEN_KEYWORDS:
            intent.excluded_allergens.append(ALLERGEN_KEYWORDS[phrase])
    intent.excluded_allergens = normalize_allergens(intent.excluded_allergens)

    # Quantity (digits or English/Hinglish word quantities like "order two masala dosas", "ek paneer butter masala")
    qty_match = re.search(r"\b(?:order|add|get|want|buy)\s+(\d{1,2})\b", low)
    if qty_match:
        intent.quantity = max(1, min(50, int(qty_match.group(1))))
    else:
        word_qty = re.search(r"\b(ek|do|teen|char|chaar|paanch|panch|one|two|three|four|five)\b", low)
        if word_qty and re.search(r"\b(add|karo|order|chahiye|lao|de do|want)\b", low):
            intent.quantity = HINGLISH_QTY_WORDS.get(word_qty.group(1), 1)

    # Dish selection from previous recommendations ("add the second one", "pehla add karo")
    if has_recommendations and re.search(r"\b(add|select|pick|choose|take|want|order|karo|daal|dal do)\b", low):
        idx_match = re.search(r"(?:option|item|dish|#)\s*(\d)", low)
        if idx_match:
            intent.selection_index = int(idx_match.group(1)) - 1
            intent.action = "add_item"
            return intent
        for word, idx in ORDINAL_MAP.items():
            if re.search(rf"\b{word}\b", low) and "minute" not in low:
                intent.selection_index = idx
                intent.action = "add_item"
                return intent

    if intent.dish_external_id and re.search(r"\b(add|order|buy|cart|karo)\b", low):
        intent.action = "add_item"
        return intent

    # Hinglish direct dish add ("Ek paneer butter masala add karo")
    hinglish_add = re.search(
        r"\b(?:ek|do|teen|\d+)?\s*([a-z][a-z\s]{2,32}?)\s+(?:add\s*karo|add\s*karde|cart\s*mein\s*daalo|daal\s*do)\b",
        low,
    )
    if hinglish_add:
        candidate = re.sub(r"\b(aur|and|ek|do|teen|please|plz)\b", " ", hinglish_add.group(1))
        candidate = re.sub(r"\s+", " ", candidate).strip()
        if candidate and candidate not in {"peanuts", "peanut", "dairy", "soy", "egg"}:
            intent.requested_dish_query = candidate

    # Restaurant name mention ("order from Spice House 7")
    rest_name_match = re.search(r"\bfrom\s+([A-Za-z0-9\s&']+?)(?:,|\.|whatever|$)", cleaned, flags=re.IGNORECASE)
    if rest_name_match:
        candidate = rest_name_match.group(1).strip()
        if candidate and candidate.lower() not in KNOWN_CITIES:
            intent.restaurant_name_query = candidate

    # Explicit dish request ("I want prawn curry", "replace paneer with something less spicy")
    replace_match = re.search(r"\breplace\s+([a-z\s]{2,25}?)\s+with\b", low)
    if replace_match:
        intent.mild = intent.mild or ("less spicy" in low or "mild" in low)
        # Search alternative dishes excluding the replaced term naturally.
        return intent

    # Explicit dish request ("I want prawn curry", "show me paneer dishes under ₹300", "order two masala dosas")
    want_match = re.search(
        r"\b(?:i want|get me|order|craving|send me|give me|bring me|show me|find me|find|show|suggest|search for|mujhe)\s+(?:\d{1,2}\s+|(?:one|two|three|four|five|ek|do|teen|char|chaar|paanch|panch)\s+)?([a-z][a-z\s]{2,40}?)(?:\s+(?:from|for|in|under|below|within|with|without|no|chahiye|ke|andar|add|karo)\b|,|\.|$)",
        low,
    )
    if want_match and not intent.requested_dish_query:
        candidate = want_match.group(1).strip()
        candidate = re.sub(r"\b(?:dishes|dish|items|item|options|option|please|plz)\b", "", candidate)
        candidate = re.sub(r"\s+", " ", candidate).strip()
        generic = {
            "something", "something nice", "something good", "food", "anything",
            "dinner", "lunch", "breakfast", "snack", "snacks", "a meal", "some food",
            "it", "that", "this", "a light jain lunch", "kuch", "khana",
            "veg", "vegetarian", "jain", "nonveg", "suitable food", "food for",
            "vegetarian restaurants", "restaurants", "restaurant", "jain friendly food",
        }
        if candidate and candidate not in generic and "something" not in candidate and "restaurant" not in candidate and "suitable" not in candidate and "jain" not in candidate:
            intent.requested_dish_query = candidate

    # Ambiguous request detection -> clarifying question
    ambiguous_phrases = (
        "something nice", "something good", "anything", "surprise me",
        "what should i eat", "i am hungry", "i'm hungry", "recommend", "help me order",
        "kuch accha", "bhook lagi",
    )
    has_constraints = any(
        [
            intent.cuisine,
            intent.is_veg is not None,
            intent.is_jain_friendly,
            intent.spicy,
            intent.mild,
            intent.cheaper,
            intent.max_price is not None,
            intent.max_eta is not None,
            intent.requested_dish_query,
            intent.restaurant_name_query,
            intent.restaurant_external_id,
            intent.excluded_allergens,
        ]
    )
    if not has_constraints and (
        any(p in low for p in ambiguous_phrases) or len(cleaned.split()) <= 3
    ):
        intent.action = "clarify"
        return intent

    return intent


CUISINE_HIGH_RISK_ALLERGENS: dict[str, tuple[str, ...]] = {
    "chinese": ("soy", "gluten", "peanut"),
    "seafood": ("shellfish",),
    "desserts": ("dairy", "tree_nut", "egg"),
}


def detect_dish_policy_conflict(
    dish_query: str | None,
    *,
    profile_diet: str,
    user_allergens: list[str],
    raw_text: str | None = None,
    cuisine: str | None = None,
) -> str | None:
    """Detect if an explicit dish or cuisine request conflicts with diet or allergens.

    Ignores negated allergen phrases like 'no peanuts' or 'peanuts mat add karna'.
    """
    target = dish_query or ""
    if not target and raw_text:
        stripped = re.sub(
            r"\b(?:no|without|bina|avoid|allergic to|free of)\s+[a-z_]+(?:\s+nut[s]?)?",
            " ",
            raw_text.lower(),
        )
        stripped = re.sub(
            r"\b[a-z_]+(?:\s+nut[s]?)?\s+(?:mat|nahi|nahin)\s*(?:add|dalna|daalna|rakhna|chahiye|karna)?",
            " ",
            stripped,
        )
        stripped = re.sub(r"\b[a-z_]+[\s-]+free\b", " ", stripped)
        target = stripped.strip()

    canonical_user_allergens = set(normalize_allergens(user_allergens))

    if cuisine:
        high_risk = CUISINE_HIGH_RISK_ALLERGENS.get(cuisine.strip().lower(), ())
        matched_risks = sorted(canonical_user_allergens.intersection(high_risk))
        if matched_risks:
            return (
                f"{cuisine} dishes commonly contain {', '.join(matched_risks)}, "
                f"which conflicts with your {', '.join(matched_risks)} allergen restriction"
            )

    if not target:
        return None
    low = target.lower()

    if profile_diet in {"veg", "jain"} and any(kw in low for kw in NONVEG_KEYWORDS):
        return f"'{target}' conflicts with your {profile_diet} dietary restriction."
    if profile_diet == "veg" and any(kw in low for kw in EGG_KEYWORDS):
        return f"'{target}' contains egg, which conflicts with your veg dietary restriction."
    if "shellfish" in canonical_user_allergens and any(
        kw in low for kw in ("prawn", "prawns", "jhinga", "shrimp", "crab", "lobster", "shellfish")
    ):
        return f"'{target}' typically contains shellfish, which conflicts with your shellfish allergen restriction."
    if "peanut" in canonical_user_allergens and ("peanut" in low or "moongfali" in low or "satay" in low):
        return f"'{target}' typically contains peanut, which conflicts with your peanut allergen restriction."
    if "dairy" in canonical_user_allergens and any(kw in low for kw in DAIRY_DISH_KEYWORDS):
        return f"'{target}' typically contains dairy, which conflicts with your dairy allergen restriction."
    if "gluten" in canonical_user_allergens and any(kw in low for kw in GLUTEN_DISH_KEYWORDS):
        return f"'{target}' typically contains gluten, which conflicts with your gluten allergen restriction."
    if "egg" in canonical_user_allergens and any(kw in low for kw in EGG_KEYWORDS):
        return f"'{target}' contains egg, which conflicts with your egg allergen restriction."
    if "soy" in canonical_user_allergens and ("soy" in low or "tofu" in low or "soya" in low):
        return f"'{target}' typically contains soy, which conflicts with your soy allergen restriction."
    if "tree_nut" in canonical_user_allergens and any(
        kw in low for kw in ("almond", "badam", "cashew", "kaju", "walnut", "pistachio")
    ):
        return f"'{target}' typically contains tree nuts, which conflicts with your tree_nut allergen restriction."
    return None
