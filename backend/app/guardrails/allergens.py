import re
from collections.abc import Iterable

CANONICAL_ALLERGEN_MAP: dict[str, str] = {
    "peanut": "peanut",
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "tree_nut": "tree_nut",
    "tree_nuts": "tree_nut",
    "tree nut": "tree_nut",
    "tree nuts": "tree_nut",
    "tree-nut": "tree_nut",
    "tree-nuts": "tree_nut",
    "nut": "tree_nut",
    "nuts": "tree_nut",
    "cashew": "tree_nut",
    "cashews": "tree_nut",
    "almond": "tree_nut",
    "almonds": "tree_nut",
    "walnut": "tree_nut",
    "walnuts": "tree_nut",
    "pistachio": "tree_nut",
    "pistachios": "tree_nut",
    "shellfish": "shellfish",
    "prawn": "shellfish",
    "prawns": "shellfish",
    "shrimp": "shellfish",
    "shrimps": "shellfish",
    "crab": "shellfish",
    "lobster": "shellfish",
    "dairy": "dairy",
    "milk": "dairy",
    "lactose": "dairy",
    "cheese": "dairy",
    "paneer": "dairy",
    "butter": "dairy",
    "ghee": "dairy",
    "cream": "dairy",
    "egg": "egg",
    "eggs": "egg",
    "gluten": "gluten",
    "wheat": "gluten",
    "soy": "soy",
    "soya": "soy",
    "soybean": "soy",
    "soybeans": "soy",
}

DISH_NAME_ALLERGEN_PATTERNS: dict[str, re.Pattern[str]] = {
    "peanut": re.compile(r"\b(peanut|peanuts|groundnut|shengdana)\b", re.IGNORECASE),
    "tree_nut": re.compile(
        r"\b(cashew|kaju|almond|badam|walnut|pistachio|pista)\b", re.IGNORECASE
    ),
    "shellfish": re.compile(
        r"\b(prawn|prawns|shrimp|shrimps|crab|lobster|shellfish)\b", re.IGNORECASE
    ),
    "dairy": re.compile(
        r"\b(paneer|cheese|butter|malai|ghee|rabri|kulfi|lassi|curd|raita)\b",
        re.IGNORECASE,
    ),
    "egg": re.compile(r"\b(egg|eggs|omelette|anda|bhurji)\b", re.IGNORECASE),
    "gluten": re.compile(
        r"\b(gluten|wheat|maida|naan|roti|paratha|kulcha|bread|pasta)\b",
        re.IGNORECASE,
    ),
    "soy": re.compile(r"\b(soy|soya|tofu|edamame)\b", re.IGNORECASE),
}


def normalize_allergen(name: str) -> str:
    cleaned = re.sub(r"\s+", " ", name.strip().lower())
    return CANONICAL_ALLERGEN_MAP.get(cleaned, cleaned)


def normalize_allergens(names: Iterable[str] | None) -> list[str]:
    if not names:
        return []
    return sorted({normalize_allergen(n) for n in names if n and n.strip()})


def check_allergens(
    dish_allergens: Iterable[str] | None,
    dish_name: str,
    user_allergens: Iterable[str] | None,
) -> list[str]:
    """Return sorted list of canonical allergens present in the dish that conflict with user."""
    forbidden = set(normalize_allergens(user_allergens))
    if not forbidden:
        return []

    present = set(normalize_allergens(dish_allergens))
    for allergen, pattern in DISH_NAME_ALLERGEN_PATTERNS.items():
        if allergen in forbidden and pattern.search(dish_name or ""):
            present.add(allergen)

    return sorted(present & forbidden)
