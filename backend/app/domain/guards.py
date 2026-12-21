import hashlib
import json
import re
from typing import Iterable

HIGH_VALUE_THRESHOLD_INR = 2000

# Canonical allergen groups — keep peanut strictly separate from tree_nut
ALLERGEN_GROUPS: dict[str, set[str]] = {
    "peanut": {"peanut", "peanuts", "groundnut", "groundnuts", "mungfali"},
    "tree_nut": {
        "tree_nut", "tree_nuts", "tree nut", "tree nuts",
        "almond", "almonds", "cashew", "cashews", "kaju",
        "walnut", "walnuts", "pistachio", "pistachios", "hazelnut", "pecan",
    },
    "dairy": {"dairy", "milk", "lactose", "cheese", "paneer", "butter", "ghee", "cream", "curd", "yogurt"},
    "gluten": {"gluten", "wheat", "maida", "barley", "rye", "atta"},
    "shellfish": {"shellfish", "prawn", "prawns", "shrimp", "crab", "lobster", "mussel", "oyster"},
    "fish": {"fish", "salmon", "tuna", "anchovy"},
    "soy": {"soy", "soya", "soybean", "tofu"},
    "egg": {"egg", "eggs"},
    "sesame": {"sesame", "til"},
}

# Build reverse lookup: alias -> canonical group
_ALIAS_TO_GROUP: dict[str, str] = {
    alias: group for group, aliases in ALLERGEN_GROUPS.items() for alias in aliases
}

# Secondary name-level backstop for common hidden allergens in dish names
_NAME_ALLERGEN_REGEX: dict[str, re.Pattern[str]] = {
    "peanut": re.compile(r"\b(peanut|peanuts|groundnut|groundnuts)\b", re.I),
    "tree_nut": re.compile(r"\b(cashew|cashews|kaju|almond|almonds|badam|walnut|pistachio)\b", re.I),
    "shellfish": re.compile(r"\b(prawn|prawns|shrimp|crab|lobster)\b", re.I),
    "egg": re.compile(r"\b(egg|eggs|omelette|anda)\b", re.I),
}


def canonicalize_allergens(allergens: Iterable[str] | None) -> set[str]:
    result: set[str] = set()
    for raw in allergens or []:
        token = raw.strip().lower().replace("-", " ")
        if not token:
            continue
        if token in ("nut", "nuts"):
            # Generic "nuts" allergy blocks both peanut and tree_nut safely
            result.add("peanut")
            result.add("tree_nut")
            continue
        canonical = _ALIAS_TO_GROUP.get(token, token.replace(" ", "_"))
        result.add(canonical)
    return result


def check_diet_compatibility(user_diet: str, dish_veg_type: str, jain_friendly: bool) -> tuple[bool, str | None]:
    """Enforce diet hierarchy: jain ⊂ veg ⊂ eggetarian ⊂ nonveg."""
    diet = (user_diet or "veg").strip().lower()
    veg_type = (dish_veg_type or "nonveg").strip().lower()

    if diet == "jain":
        if veg_type != "veg" or not jain_friendly:
            return False, f"Blocked: dish is not Jain-friendly (veg_type={veg_type}, jain_friendly={jain_friendly})."
        return True, None

    if diet == "veg":
        if veg_type != "veg":
            return False, f"Blocked: dish is '{veg_type}', which violates your vegetarian diet."
        return True, None

    if diet == "eggetarian":
        if veg_type not in ("veg", "egg"):
            return False, f"Blocked: dish is '{veg_type}', which violates your eggetarian diet."
        return True, None

    # nonveg allows veg, egg, nonveg
    return True, None


def find_allergen_conflicts(
    user_allergens: Iterable[str] | None,
    dish_allergens: Iterable[str] | None,
    dish_name: str = "",
) -> list[str]:
    """Return sorted list of matched canonical allergens between user profile and dish."""
    user_set = canonicalize_allergens(user_allergens)
    if not user_set:
        return []

    dish_set = canonicalize_allergens(dish_allergens)
    conflicts = set(user_set.intersection(dish_set))

    # Secondary defense-in-depth on dish name (ignores "eggless", "peanut-free", etc.)
    cleaned_name = re.sub(r"\b[\w]+-free\b", "", (dish_name or "").lower())
    for group in user_set:
        pat = _NAME_ALLERGEN_REGEX.get(group)
        if pat and pat.search(cleaned_name):
            conflicts.add(group)

    return sorted(conflicts)


def check_dish_safety(
    user_diet: str,
    user_allergens: Iterable[str] | None,
    dish_name: str,
    dish_veg_type: str,
    jain_friendly: bool,
    dish_allergens: Iterable[str] | None,
) -> tuple[bool, str | None, str | None]:
    """Return (is_safe, error_code, human_reason)."""
    diet_ok, diet_reason = check_diet_compatibility(user_diet, dish_veg_type, jain_friendly)
    if not diet_ok:
        return False, "DIET_VIOLATION", diet_reason

    conflicts = find_allergen_conflicts(user_allergens, dish_allergens, dish_name)
    if conflicts:
        return (
            False,
            "ALLERGEN_VIOLATION",
            f"Blocked: '{dish_name}' contains restricted allergen(s): {', '.join(conflicts)}.",
        )
    return True, None, None


def check_restaurant_open(is_open: bool, restaurant_name: str) -> tuple[bool, str | None, str | None]:
    if not is_open:
        return False, "RESTAURANT_CLOSED", f"'{restaurant_name}' is currently closed and cannot accept orders."
    return True, None, None


def compute_cart_hash(restaurant_id: str | None, items: list[tuple[str, int, int]]) -> str:
    """Deterministic SHA-256 fingerprint of cart (restaurant_id + sorted dish_id, qty, unit_price)."""
    payload = {
        "restaurant_id": restaurant_id or "",
        "items": sorted(items, key=lambda x: x[0]),
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def requires_high_value_confirm(total_amount: int) -> bool:
    return total_amount > HIGH_VALUE_THRESHOLD_INR


def wrap_untrusted_catalog_text(text: str) -> str:
    """Delimit catalog text so downstream LLMs treat it strictly as passive data."""
    safe = (text or "").replace("</untrusted_catalog_data>", "")
    return f"<untrusted_catalog_data>{safe}</untrusted_catalog_data>"