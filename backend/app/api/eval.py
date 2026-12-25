from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import enforce_eval_rate_limit
from backend.app.db import get_db
from backend.app.models import User
from backend.app.schemas.auth import EvalTokenRequest, EvalTokenResponse
from backend.app.services.auth_service import create_access_token, resolve_city_defaults

router = APIRouter(prefix="/api/eval", tags=["eval"])


@router.post(
    "/token",
    response_model=EvalTokenResponse,
    dependencies=[Depends(enforce_eval_rate_limit)],
)
async def create_eval_token(
    payload: EvalTokenRequest,
    db: AsyncSession = Depends(get_db),
) -> EvalTokenResponse:
    """Create a fresh isolated evaluation user and return an MCP/API bearer token."""
    city, lat, lng, address = resolve_city_defaults(payload.city)
    user = User(
        name=f"Eval User ({city}/{payload.diet})",
        diet=payload.diet,
        allergens=payload.allergens,
        city=city,
        lat=lat,
        lng=lng,
        delivery_address=address,
        budget=payload.budget,
        preferences={},
        is_eval_user=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    token = create_access_token(user.id)
    return EvalTokenResponse(token=token)
