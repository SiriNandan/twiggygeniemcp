"""Canonical delivery ETA calculation shared across catalog, cart, orders, and MCP.

Formula:
- Great-circle distance `dist_km` via Haversine (`EARTH_RADIUS_KM = 6371.0`).
- `travel_minutes = max(5, round(dist_km * 2.2))` (`2.2 min/km`, ~27.3 km/h city speed, 5 min floor).
- Dish ETA: `dish.prep_minutes + travel_minutes`.
- Restaurant summary ETA: `min(eligible dish.prep_minutes) + travel_minutes`.
- Cart / Order ETA: `max(cart_item.prep_minutes) + travel_minutes`.
"""

import math

EARTH_RADIUS_KM = 6371.0
MINUTES_PER_KM = 2.2
MIN_TRAVEL_MINUTES = 5


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    if lat1 == lat2 and lng1 == lng2:
        return 0.0
    dlat = math.radians(lat2 - lat1)
    dlng = math.radians(lng2 - lng1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(dlng / 2) ** 2
    )
    return 2.0 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def calculate_travel_minutes(
    user_lat: float, user_lng: float, rest_lat: float, rest_lng: float
) -> int:
    dist_km = haversine_km(user_lat, user_lng, rest_lat, rest_lng)
    return max(MIN_TRAVEL_MINUTES, round(dist_km * MINUTES_PER_KM))


def calculate_eta_minutes(
    user_lat: float,
    user_lng: float,
    rest_lat: float,
    rest_lng: float,
    prep_minutes: int,
) -> int:
    return int(prep_minutes) + calculate_travel_minutes(
        user_lat, user_lng, rest_lat, rest_lng
    )
