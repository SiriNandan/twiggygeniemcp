from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import get_current_user
from backend.app.db import get_db
from backend.app.models import User
from backend.app.schemas.cart import AddCartItemRequest
from backend.app.services.cart_service import (
    add_to_cart_service,
    clear_cart_service,
    view_cart_service,
)

router = APIRouter(prefix="/api/cart", tags=["cart"])


@router.get("")
async def get_cart(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await view_cart_service(db, current_user)


@router.post("/items")
async def update_cart_items(
    payload: AddCartItemRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await add_to_cart_service(
        db,
        current_user,
        dish_id=payload.dish_id,
        quantity=payload.quantity,
        replace_cart=payload.replace_cart,
        set_quantity=payload.set_quantity,
    )


@router.delete("")
async def delete_cart(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await clear_cart_service(db, current_user)
