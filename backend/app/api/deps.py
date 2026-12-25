from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.config import get_settings
from backend.app.db import get_db
from backend.app.models import User
from backend.app.services.auth_service import decode_access_token, rate_limiter


def extract_bearer_token(authorization: str | None = Header(default=None)) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or malformed Authorization Bearer header",
        )
    token = authorization[7:].strip()
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Empty bearer token",
        )
    return token


async def get_current_user(
    token: str = Depends(extract_bearer_token),
    db: AsyncSession = Depends(get_db),
) -> User:
    try:
        user_id = decode_access_token(token)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc

    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )
    return user


def _client_ip(request: Request) -> str:
    xff = request.headers.get("x-forwarded-for", "")
    if xff.strip():
        return xff.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _enforce_rate_limit(request: Request, bucket: str, limit_per_minute: int) -> None:
    settings = get_settings()
    if not settings.enable_rate_limit:
        return
    ip = _client_ip(request)
    if not rate_limiter.check(f"{bucket}:{ip}", limit_per_minute):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "code": "RATE_LIMITED",
                "message": "Rate limit exceeded. Please try again shortly.",
            },
        )


def enforce_eval_rate_limit(request: Request) -> None:
    _enforce_rate_limit(request, "eval", get_settings().eval_rate_limit_per_minute)


def enforce_auth_rate_limit(request: Request) -> None:
    _enforce_rate_limit(request, "auth", get_settings().auth_rate_limit_per_minute)


def enforce_chat_rate_limit(request: Request) -> None:
    _enforce_rate_limit(request, "chat", get_settings().chat_rate_limit_per_minute)
