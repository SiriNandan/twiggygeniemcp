from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
import time

import bcrypt
from jose import JWTError, jwt

from backend.app.config import get_settings

CITY_COORDS: dict[str, tuple[float, float]] = {
    "bengaluru": (12.9716, 77.5946),
    "bangalore": (12.9716, 77.5946),
    "mumbai": (19.0760, 72.8777),
    "delhi": (28.6139, 77.2090),
    "hyderabad": (17.3850, 78.4867),
    "chennai": (13.0827, 80.2707),
    "pune": (18.5204, 73.8567),
}

CANONICAL_CITIES: dict[str, str] = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "mumbai": "Mumbai",
    "delhi": "Delhi",
    "hyderabad": "Hyderabad",
    "chennai": "Chennai",
    "pune": "Pune",
}


def resolve_city_defaults(city: str | None) -> tuple[str, float, float, str]:
    key = (city or "Bengaluru").strip().lower()
    canonical = CANONICAL_CITIES.get(key, (city or "Bengaluru").strip() or "Bengaluru")
    lat, lng = CITY_COORDS.get(key, CITY_COORDS["bengaluru"])
    address = f"Central {canonical}, India"
    return canonical, lat, lng, address


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str | None) -> bool:
    if not password_hash:
        return False
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))


def create_access_token(user_id: str) -> str:
    settings = get_settings()
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
    payload = {"sub": user_id, "exp": expire}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> str:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token, settings.jwt_secret, algorithms=[settings.jwt_algorithm]
        )
        user_id = payload.get("sub")
        if not user_id or not isinstance(user_id, str):
            raise ValueError("Missing subject in token")
        return user_id
    except JWTError as exc:
        raise ValueError("Invalid or expired token") from exc


class SlidingWindowRateLimiter:
    """Lightweight in-memory per-IP rate limiter to protect public endpoints on Render."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, limit_per_minute: int) -> bool:
        now = time.monotonic()
        cutoff = now - 60.0
        q = self._hits.get(key)
        if q is not None:
            while q and q[0] < cutoff:
                q.popleft()
            if not q:
                self._hits.pop(key, None)
                q = None
        if q is None:
            q = self._hits[key]
        if len(q) >= limit_per_minute:
            return False
        q.append(now)
        return True


rate_limiter = SlidingWindowRateLimiter()
