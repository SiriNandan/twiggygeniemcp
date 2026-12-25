from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import get_current_user
from backend.app.db import get_db
from backend.app.models import User
from backend.app.schemas.catalog import MenuResponse, RestaurantSearchResponse
from backend.app.services.catalog_service import (
    get_menu_service,
    search_restaurants_service,
)

router = APIRouter(prefix="/api/restaurants", tags=["restaurants"])


@router.get("", response_model=RestaurantSearchResponse)
async def list_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    max_price: int | None = Query(default=None, ge=1),
    max_total: int | None = Query(default=None, ge=1),
    min_rating: float | None = Query(default=None, ge=0.0, le=5.0),
    max_eta: int | None = Query(default=None, ge=5),
    spice_level: int | None = Query(default=None, ge=0, le=5),
    min_spice_level: int | None = Query(default=None, ge=0, le=5),
    max_spice_level: int | None = Query(default=None, ge=0, le=5),
    only_open: bool = True,
    query: str | None = None,
    limit: int = Query(default=10, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RestaurantSearchResponse:
    data = await search_restaurants_service(
        db,
        current_user,
        city=city,
        cuisine=cuisine,
        max_price=max_price,
        max_total=max_total,
        min_rating=min_rating,
        max_eta=max_eta,
        spice_level=spice_level,
        min_spice_level=min_spice_level,
        max_spice_level=max_spice_level,
        only_open=only_open,
        query=query,
        limit=limit,
    )
    return RestaurantSearchResponse(**data)


@router.get("/{restaurant_id}/menu", response_model=MenuResponse)
async def get_restaurant_menu(
    restaurant_id: str,
    include_ineligible: bool = False,
    max_price: int | None = Query(default=None, ge=1),
    max_total: int | None = Query(default=None, ge=1),
    spice_level: int | None = Query(default=None, ge=0, le=5),
    min_spice_level: int | None = Query(default=None, ge=0, le=5),
    max_spice_level: int | None = Query(default=None, ge=0, le=5),
    query: str | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MenuResponse:
    try:
        data = await get_menu_service(
            db,
            current_user,
            restaurant_id,
            include_ineligible=include_ineligible,
            max_price=max_price,
        max_total=max_total,
            spice_level=spice_level,
            min_spice_level=min_spice_level,
            max_spice_level=max_spice_level,
            query=query,
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    return MenuResponse(**data)
