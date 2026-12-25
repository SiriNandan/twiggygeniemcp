import asyncio
from collections.abc import AsyncGenerator
import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from backend.app.api.deps import get_current_user
from backend.app.config import get_settings
from backend.app.db import get_db, get_session_factory
from backend.app.models import User
from backend.app.schemas.order import PlaceOrderRequest
from backend.app.services.auth_service import decode_access_token
from backend.app.services.order_service import (
    cancel_order_service,
    list_orders_service,
    place_order_service,
    preview_order_service,
    track_order_service,
)

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.post("/preview")
async def preview_order(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await preview_order_service(db, current_user)


@router.post("", status_code=status.HTTP_201_CREATED)
async def place_order(
    payload: PlaceOrderRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await place_order_service(
        db,
        current_user,
        confirmation_id=payload.confirmation_id,
        high_value_confirmed=payload.high_value_confirmed,
    )


@router.get("")
async def list_orders(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await list_orders_service(db, current_user)


@router.get("/{order_id}")
async def get_order(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await track_order_service(db, current_user, order_id)


@router.post("/{order_id}/cancel")
async def cancel_order(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await cancel_order_service(db, current_user, order_id)


@router.get("/{order_id}/events")
async def stream_order_events(
    order_id: str,
    token: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> EventSourceResponse:
    """Live SSE order status stream (G3). Accepts ?token= query param for browser EventSource."""
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing token query parameter",
        )
    try:
        user_id = decode_access_token(token)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)
        ) from exc

    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found"
        )

    # Initial check before starting stream (handled by central CommerceError handler if invalid)
    initial = await track_order_service(db, user, order_id)

    poll_interval = max(2, min(5, get_settings().order_sim_step_seconds // 3))

    async def _event_gen() -> AsyncGenerator[dict[str, str], None]:
        last_status = initial["status"]
        yield {"event": "order_status", "data": json.dumps(initial)}
        if last_status in ("DELIVERED", "CANCELLED"):
            return

        factory = get_session_factory()
        for _ in range(120):
            await asyncio.sleep(poll_interval)
            async with factory() as s:
                u = await s.get(User, user_id)
                if u is None:
                    break
                current = await track_order_service(s, u, order_id)
                if current["status"] != last_status:
                    last_status = current["status"]
                    yield {"event": "order_status", "data": json.dumps(current)}
                if last_status in ("DELIVERED", "CANCELLED"):
                    break

    return EventSourceResponse(_event_gen())
