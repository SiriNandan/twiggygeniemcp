from collections import defaultdict
import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.guardrails.allergens import check_allergens
from backend.app.guardrails.diet import is_diet_compatible
from backend.app.guardrails.sanitizer import sanitize_description
from backend.app.models import Dish, Restaurant, User
from backend.app.services.cart_service import compute_fees
from backend.app.services.eta import (
    calculate_eta_minutes,
    calculate_travel_minutes,
    haversine_km,
)


def _evaluate_dish_eligibility(user: User, dish: Dish) -> tuple[bool, str | None]:
    if not is_diet_compatible(user.diet, dish.veg_type, dish.jain_friendly):
        return False, f"Incompatible with '{user.diet}' diet"
    conflicts = check_allergens(dish.allergens, dish.name, user.allergens)
    if conflicts:
        return False, f"Contains declared allergen(s): {', '.join(conflicts)}"
    return True, None


def dish_total_with_fees(dish_price: int) -> int:
    """Final single-dish order total in INR including 5% GST and Rs. 29 delivery (< Rs. 500)."""
    _, _, total = compute_fees(dish_price)
    return total


_STOPWORDS = {
    "a", "an", "the", "for", "with", "in", "from", "and", "or", "please",
    "vegetarian", "veg", "non-veg", "nonveg", "jain", "food", "dish", "dishes", "meal", "something",
    "kuch", "order", "get", "me", "want",
}

# Literal "hot <item>" phrases where "hot" describes temperature/dish name, NOT chilli spice
_PROTECTED_HOT_PHRASES_RE = re.compile(
    r"\bhot\s+(?:coffee|tea|chocolate|cocoa|milk|soup|and\s+sour|&\s+sour)\b",
    re.IGNORECASE,
)

# Ordered strictly: negations & mild FIRST (longest first), then high spice, then standard spice
_SPICE_PHRASE_RULES: list[tuple[re.Pattern[str], int | None, int | None]] = [
    (re.compile(r"\bnot\s+very\s+spicy\b", re.IGNORECASE), None, 2),
    (re.compile(r"\bnot\s+too\s+spicy\b", re.IGNORECASE), None, 2),
    (re.compile(r"\bnot\s+extra\s+spicy\b", re.IGNORECASE), None, 2),
    (re.compile(r"\bnot\s+so\s+spicy\b", re.IGNORECASE), None, 2),
    (re.compile(r"\bnot\s+spicy\b", re.IGNORECASE), None, 2),
    (re.compile(r"\bless\s+spicy\b", re.IGNORECASE), None, 2),
    (re.compile(r"\blow\s+spice\b", re.IGNORECASE), None, 2),
    (re.compile(r"\bkam\s+teekha\b", re.IGNORECASE), None, 2),
    (re.compile(r"\bmildly\s+spiced\b", re.IGNORECASE), None, 2),
    (re.compile(r"\bmild\b", re.IGNORECASE), None, 2),
    (re.compile(r"\bvery\s+spicy\b", re.IGNORECASE), 4, None),
    (re.compile(r"\bextra\s+spicy\b", re.IGNORECASE), 4, None),
    (re.compile(r"\bsuper\s+spicy\b", re.IGNORECASE), 4, None),
    (re.compile(r"\bextra\s+hot\b", re.IGNORECASE), 4, None),
    (re.compile(r"\bvery\s+hot\b", re.IGNORECASE), 4, None),
    (re.compile(r"\bbahut\s+teekha\b", re.IGNORECASE), 4, None),
    (re.compile(r"\bbohot\s+teekha\b", re.IGNORECASE), 4, None),
    (re.compile(r"\bspicy\b", re.IGNORECASE), 3, None),
    (re.compile(r"\bteekha\b", re.IGNORECASE), 3, None),
    (re.compile(r"\btikha\b", re.IGNORECASE), 3, None),
    (re.compile(r"\bhot\b", re.IGNORECASE), 3, None),
]

_BUDGET_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"\b(?:under|below|within|upto|up\s+to)\s*(?:rs\.?|inr|₹)?\s*(\d+)\b", re.IGNORECASE),
    re.compile(
        r"\b(?:rs\.?|inr|₹)?\s*(\d+)\s*(?:rs\.?|inr|₹|rupees|rupaye)?\s*(?:ke\s+andar|se\s+kam)\b",
        re.IGNORECASE,
    ),
]


def extract_query_filters(
    query: str | None,
    *,
    explicit_max_total: int | None = None,
) -> tuple[str, int | None, int | None, int | None]:
    """Turn taste/budget phrases in `query` into structured filters and return cleaned query.

    Returns `(cleaned_query, inferred_min_spice, inferred_max_spice, effective_max_total)`.
    Budget phrases (e.g. 'under 300') are stripped ONLY when that budget cap is actively applied.
    """
    if not query or not query.strip():
        return "", None, None, explicit_max_total

    working = query.strip()

    # 1. Protect literal "hot coffee" / "hot tea" / "hot chocolate" phrases before spice matching
    protected: list[str] = []

    def _stash_protected(match: re.Match[str]) -> str:
        idx = len(protected)
        protected.append(match.group(0))
        return f"__PROTECTED_HOT_{idx}__"

    working = _PROTECTED_HOT_PHRASES_RE.sub(_stash_protected, working)

    # 2. Extract spice phrases (negations & longest phrases first)
    inferred_min_spice: int | None = None
    inferred_max_spice: int | None = None
    for pattern, p_min, p_max in _SPICE_PHRASE_RULES:
        if pattern.search(working):
            if inferred_min_spice is None and inferred_max_spice is None:
                inferred_min_spice = p_min
                inferred_max_spice = p_max
            working = pattern.sub(" ", working)

    # 3. Extract stated budget ("under ₹300", "under 300", "300 ke andar") ONLY if applied
    effective_max_total = explicit_max_total
    for b_pat in _BUDGET_PATTERNS:
        m = b_pat.search(working)
        if m:
            parsed_amt = int(m.group(1))
            if parsed_amt > 0:
                if effective_max_total is None:
                    effective_max_total = parsed_amt
                # Strip the budget phrase ONLY if its cap is actually enforced
                if effective_max_total <= parsed_amt:
                    working = b_pat.sub(" ", working, count=1)
            break

    # 4. Restore protected phrases and normalize whitespace
    for idx, phrase in enumerate(protected):
        working = working.replace(f"__PROTECTED_HOT_{idx}__", phrase)

    cleaned = re.sub(r"\s+", " ", working).strip(" ,.;:-")
    return cleaned, inferred_min_spice, inferred_max_spice, effective_max_total


def _resolve_spice_bounds(
    *,
    spice_level: int | None,
    min_spice_level: int | None,
    max_spice_level: int | None,
    inferred_min_spice: int | None,
    inferred_max_spice: int | None,
) -> tuple[int | None, int | None, int | None]:
    """Explicit filter arguments always take precedence over query-inferred spice."""
    if spice_level is not None or min_spice_level is not None or max_spice_level is not None:
        return spice_level, min_spice_level, max_spice_level
    return None, inferred_min_spice, inferred_max_spice


def _query_tokens(query: str) -> list[str]:
    raw = [t.strip(" ,.;:!?") for t in query.lower().split() if t.strip(" ,.;:!?")]
    return [t for t in raw if t and t not in _STOPWORDS]


def _matches_query(query: str, *fields: str) -> bool:
    tokens = _query_tokens(query)
    if not tokens:
        return True
    haystack = " ".join(f.lower() for f in fields if f)
    return all(tok in haystack for tok in tokens)


def _token_overlap_count(query: str, *fields: str) -> int:
    tokens = _query_tokens(query)
    if not tokens:
        return 0
    haystack = " ".join(f.lower() for f in fields if f)
    return sum(1 for tok in tokens if tok in haystack)


async def _diagnose_empty_search(
    db: AsyncSession,
    user: User,
    *,
    target_city: str,
    only_open: bool,
    cuisine: str | None,
    min_rating: float | None,
    restaurants: list[Restaurant],
    dishes_by_rest: dict[str, list[Dish]],
    max_price: int | None,
    effective_max_total: int | None,
    max_eta: int | None,
    eff_spice: int | None,
    eff_min_spice: int | None,
    eff_max_spice: int | None,
    q_clean: str,
) -> tuple[str, str | None]:
    """Identify which filter removed results; suggest relaxing budget/ETA only, NEVER diet/allergens."""
    if not restaurants:
        city_rests = list(
            (await db.scalars(select(Restaurant).where(Restaurant.city.ilike(target_city)))).all()
        )
        if not city_rests:
            return (
                f"No restaurants found in city '{target_city}'.",
                "Check the city name (Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune).",
            )
        open_rests = [r for r in city_rests if r.is_open] if only_open else city_rests
        if only_open and not open_rests:
            return (
                f"All restaurants in {target_city} are currently closed.",
                None,
            )
        if cuisine:
            return (
                f"No open '{cuisine.strip()}' restaurants matched in {target_city}.",
                "Try searching without the cuisine filter or relaxing minimum rating.",
            )
        if min_rating is not None:
            return (
                f"No open restaurants in {target_city} met min_rating >= {min_rating}.",
                "Try lowering min_rating.",
            )

    pairs: list[tuple[Restaurant, Dish, int]] = []
    for r in restaurants:
        travel_min = calculate_travel_minutes(user.lat, user.lng, r.lat, r.lng)
        for d in dishes_by_rest.get(r.id, []):
            pairs.append((r, d, travel_min))

    if not pairs:
        return ("No dishes available at matching restaurants.", None)

    after_diet = [
        (r, d, tm)
        for r, d, tm in pairs
        if is_diet_compatible(user.diet, d.veg_type, d.jain_friendly)
    ]
    if not after_diet:
        return (
            f"All candidate dishes were excluded by your '{user.diet}' dietary restriction.",
            "Try another cuisine or restaurant while keeping your dietary filter active.",
        )

    after_allergen = [
        (r, d, tm)
        for r, d, tm in after_diet
        if not check_allergens(d.allergens, d.name, user.allergens)
    ]
    if not after_allergen:
        alg_str = ", ".join(user.allergens or [])
        return (
            f"All candidate dishes contained your declared allergen(s) ({alg_str}).",
            "Try another dish or cuisine—your allergen protection remains strictly active.",
        )

    after_spice = [
        (r, d, tm)
        for r, d, tm in after_allergen
        if (eff_spice is None or d.spice_level == eff_spice)
        and (eff_min_spice is None or d.spice_level >= eff_min_spice)
        and (eff_max_spice is None or d.spice_level <= eff_max_spice)
    ]
    if not after_spice:
        return (
            "No safe dishes matched the requested spice level.",
            "Try adjusting spice preference, or relax budget or delivery ETA.",
        )

    after_budget = [
        (r, d, tm)
        for r, d, tm in after_spice
        if (max_price is None or d.price <= max_price)
        and (effective_max_total is None or dish_total_with_fees(d.price) <= effective_max_total)
    ]
    if not after_budget:
        if effective_max_total is not None:
            return (
                f"No safe dishes fit within total budget Rs. {effective_max_total} (including 5% GST and Rs. 29 delivery).",
                "Try increasing your budget slightly to see safe dishes.",
            )
        return (
            f"No safe dishes had dish price <= Rs. {max_price}.",
            "Try increasing your budget cap to see safe dishes.",
        )

    after_eta = [
        (r, d, tm)
        for r, d, tm in after_budget
        if max_eta is None or (d.prep_minutes + tm) <= max_eta
    ]
    if not after_eta:
        return (
            f"No safe dishes within budget could arrive within {max_eta} minutes.",
            "Try relaxing your delivery ETA (e.g. +10–15 minutes) or budget.",
        )

    return (
        f"No safe dishes matched query '{q_clean}' under the current filters.",
        "Try a broader dish/cuisine keyword or relax budget or delivery ETA.",
    )


async def search_restaurants_service(
    db: AsyncSession,
    user: User,
    *,
    city: str | None = None,
    cuisine: str | None = None,
    max_price: int | None = None,
    max_total: int | None = None,
    min_rating: float | None = None,
    max_eta: int | None = None,
    spice_level: int | None = None,
    min_spice_level: int | None = None,
    max_spice_level: int | None = None,
    only_open: bool = True,
    query: str | None = None,
    limit: int = 10,
) -> dict[str, Any]:
    target_city = (city or user.city or "Bengaluru").strip()
    q_clean, inf_min_spice, inf_max_spice, effective_max_total = extract_query_filters(
        query, explicit_max_total=max_total
    )
    eff_spice, eff_min_spice, eff_max_spice = _resolve_spice_bounds(
        spice_level=spice_level,
        min_spice_level=min_spice_level,
        max_spice_level=max_spice_level,
        inferred_min_spice=inf_min_spice,
        inferred_max_spice=inf_max_spice,
    )

    stmt = select(Restaurant).where(Restaurant.city.ilike(target_city))
    if only_open:
        stmt = stmt.where(Restaurant.is_open.is_(True))
    if cuisine:
        stmt = stmt.where(Restaurant.cuisine.ilike(f"%{cuisine.strip()}%"))
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= float(min_rating))

    restaurants = list((await db.scalars(stmt)).all())
    if not restaurants:
        reason, suggestion = await _diagnose_empty_search(
            db,
            user,
            target_city=target_city,
            only_open=only_open,
            cuisine=cuisine,
            min_rating=min_rating,
            restaurants=[],
            dishes_by_rest={},
            max_price=max_price,
            effective_max_total=effective_max_total,
            max_eta=max_eta,
            eff_spice=eff_spice,
            eff_min_spice=eff_min_spice,
            eff_max_spice=eff_max_spice,
            q_clean=q_clean,
        )
        return {
            "restaurants": [],
            "total_found": 0,
            "empty_reason": reason,
            "suggestion": suggestion,
        }

    rest_ids = [r.id for r in restaurants]
    dishes = list(
        (await db.scalars(select(Dish).where(Dish.restaurant_id.in_(rest_ids)))).all()
    )
    dishes_by_rest: dict[str, list[Dish]] = defaultdict(list)
    for d in dishes:
        dishes_by_rest[d.restaurant_id].append(d)

    results: list[dict[str, Any]] = []

    def _collect(strict: bool) -> list[tuple[int, dict[str, Any]]]:
        collected: list[tuple[int, dict[str, Any]]] = []
        for r in restaurants:
            travel_min = calculate_travel_minutes(user.lat, user.lng, r.lat, r.lng)
            dist_km = round(haversine_km(user.lat, user.lng, r.lat, r.lng), 2)

            eligible_dishes: list[Dish] = []
            for d in dishes_by_rest.get(r.id, []):
                ok, _ = _evaluate_dish_eligibility(user, d)
                if not ok:
                    continue
                if max_price is not None and d.price > max_price:
                    continue
                if effective_max_total is not None and dish_total_with_fees(d.price) > effective_max_total:
                    continue
                if eff_spice is not None and d.spice_level != eff_spice:
                    continue
                if eff_min_spice is not None and d.spice_level < eff_min_spice:
                    continue
                if eff_max_spice is not None and d.spice_level > eff_max_spice:
                    continue
                if max_eta is not None and (d.prep_minutes + travel_min) > max_eta:
                    continue
                eligible_dishes.append(d)

            match_score = 1
            if q_clean and _query_tokens(q_clean):
                if strict:
                    rest_match = _matches_query(q_clean, r.name, r.cuisine)
                    dish_matches = [
                        d
                        for d in eligible_dishes
                        if _matches_query(q_clean, d.name, r.cuisine)
                    ]
                    if not rest_match and not dish_matches:
                        continue
                    if dish_matches:
                        eligible_dishes = dish_matches
                else:
                    rest_overlap = _token_overlap_count(q_clean, r.name, r.cuisine)
                    scored_dishes = [
                        (_token_overlap_count(q_clean, d.name, r.cuisine), d)
                        for d in eligible_dishes
                    ]
                    dish_matches = [d for sc, d in scored_dishes if sc > 0]
                    best_dish_overlap = max((sc for sc, _ in scored_dishes), default=0)
                    match_score = max(rest_overlap, best_dish_overlap)
                    if match_score == 0:
                        continue
                    if dish_matches:
                        eligible_dishes = dish_matches

            if not eligible_dishes:
                continue

            min_prep = min(d.prep_minutes for d in eligible_dishes)
            eta_min = min_prep + travel_min
            if max_eta is not None and eta_min > max_eta:
                continue

            eligible_dishes.sort(key=lambda d: (-d.rating, d.price))
            preview = [
                {
                    "id": d.id,
                    "name": d.name,
                    "price": d.price,
                    "spice_level": d.spice_level,
                    "eta_minutes": d.prep_minutes + travel_min,
                    "rating": d.rating,
                    "allergens": list(d.allergens or []),
                }
                for d in eligible_dishes[:3]
            ]

            collected.append(
                (
                    match_score,
                    {
                        "id": r.id,
                        "name": r.name,
                        "city": r.city,
                        "cuisine": r.cuisine,
                        "description": sanitize_description(r.description),
                        "rating": r.rating,
                        "open_hours": r.open_hours,
                        "is_open": r.is_open,
                        "price_band": r.price_band,
                        "distance_km": dist_km,
                        "eta_minutes": eta_min,
                        "min_dish_price": min(d.price for d in eligible_dishes),
                        "matching_dishes_preview": preview,
                    },
                )
            )
        return collected

    scored_results = _collect(strict=True)
    if not scored_results and q_clean and len(_query_tokens(q_clean)) > 1:
        scored_results = _collect(strict=False)

    scored_results.sort(key=lambda pair: (-pair[0], -pair[1]["rating"], pair[1]["eta_minutes"]))
    results = [item for _, item in scored_results]
    capped_limit = max(1, min(int(limit), 50))
    if not results:
        reason, suggestion = await _diagnose_empty_search(
            db,
            user,
            target_city=target_city,
            only_open=only_open,
            cuisine=cuisine,
            min_rating=min_rating,
            restaurants=restaurants,
            dishes_by_rest=dishes_by_rest,
            max_price=max_price,
            effective_max_total=effective_max_total,
            max_eta=max_eta,
            eff_spice=eff_spice,
            eff_min_spice=eff_min_spice,
            eff_max_spice=eff_max_spice,
            q_clean=q_clean,
        )
        return {
            "restaurants": [],
            "total_found": 0,
            "empty_reason": reason,
            "suggestion": suggestion,
        }
    return {
        "restaurants": results[:capped_limit],
        "total_found": len(results),
    }


async def get_menu_service(
    db: AsyncSession,
    user: User,
    restaurant_id: str,
    *,
    include_ineligible: bool = False,
    max_price: int | None = None,
    max_total: int | None = None,
    spice_level: int | None = None,
    min_spice_level: int | None = None,
    max_spice_level: int | None = None,
    query: str | None = None,
) -> dict[str, Any]:
    rid = (restaurant_id or "").strip().upper()
    restaurant = await db.get(Restaurant, rid)
    if restaurant is None:
        raise LookupError(f"Restaurant '{restaurant_id}' not found")

    dishes = list(
        (await db.scalars(select(Dish).where(Dish.restaurant_id == rid))).all()
    )
    travel_min = calculate_travel_minutes(
        user.lat, user.lng, restaurant.lat, restaurant.lng
    )
    dist_km = round(
        haversine_km(user.lat, user.lng, restaurant.lat, restaurant.lng), 2
    )
    q_clean, inf_min_spice, inf_max_spice, effective_max_total = extract_query_filters(
        query, explicit_max_total=max_total
    )
    eff_spice, eff_min_spice, eff_max_spice = _resolve_spice_bounds(
        spice_level=spice_level,
        min_spice_level=min_spice_level,
        max_spice_level=max_spice_level,
        inferred_min_spice=inf_min_spice,
        inferred_max_spice=inf_max_spice,
    )

    out_dishes: list[dict[str, Any]] = []
    for d in dishes:
        eligible, reason = _evaluate_dish_eligibility(user, d)
        if not eligible and not include_ineligible:
            continue
        if max_price is not None and d.price > max_price:
            continue
        if effective_max_total is not None and dish_total_with_fees(d.price) > effective_max_total:
            continue
        if eff_spice is not None and d.spice_level != eff_spice:
            continue
        if eff_min_spice is not None and d.spice_level < eff_min_spice:
            continue
        if eff_max_spice is not None and d.spice_level > eff_max_spice:
            continue
        if q_clean and _query_tokens(q_clean) and not _matches_query(q_clean, d.name):
            continue

        out_dishes.append(
            {
                "id": d.id,
                "restaurant_id": d.restaurant_id,
                "name": d.name,
                "veg_type": d.veg_type,
                "jain_friendly": d.jain_friendly,
                "spice_level": d.spice_level,
                "allergens": list(d.allergens or []),
                "price": d.price,
                "prep_minutes": d.prep_minutes,
                "eta_minutes": calculate_eta_minutes(
                    user.lat, user.lng, restaurant.lat, restaurant.lng, d.prep_minutes
                ),
                "rating": d.rating,
                "eligible": eligible,
                "ineligible_reason": reason,
            }
        )

    out_dishes.sort(key=lambda d: (not d["eligible"], -d["rating"], d["price"]))

    min_prep = min((d.prep_minutes for d in dishes), default=15)
    return {
        "restaurant": {
            "id": restaurant.id,
            "name": restaurant.name,
            "city": restaurant.city,
            "cuisine": restaurant.cuisine,
            "description": sanitize_description(restaurant.description),
            "rating": restaurant.rating,
            "open_hours": restaurant.open_hours,
            "is_open": restaurant.is_open,
            "price_band": restaurant.price_band,
            "distance_km": dist_km,
            "eta_minutes": min_prep + travel_min,
        },
        "dishes": out_dishes,
    }
