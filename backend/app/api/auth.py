from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import enforce_auth_rate_limit, get_current_user
from backend.app.db import get_db
from backend.app.models import User
from backend.app.schemas.auth import (
    AuthResponse,
    LoginRequest,
    RegisterRequest,
    UserOut,
    UserUpdateRequest,
)
from backend.app.services.auth_service import (
    create_access_token,
    hash_password,
    resolve_city_defaults,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _to_user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        name=user.name,
        diet=user.diet,
        allergens=list(user.allergens or []),
        city=user.city,
        lat=user.lat,
        lng=user.lng,
        delivery_address=user.delivery_address,
        budget=user.budget,
        preferences=dict(user.preferences or {}),
        is_eval_user=user.is_eval_user,
    )


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_auth_rate_limit)],
)
async def register(payload: RegisterRequest, db: AsyncSession = Depends(get_db)) -> AuthResponse:
    email_norm = payload.email.strip().lower()
    existing = await db.scalar(select(User).where(User.email == email_norm))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )

    city, lat, lng, default_addr = resolve_city_defaults(payload.city)
    user = User(
        email=email_norm,
        password_hash=hash_password(payload.password),
        name=payload.name.strip() or "Twiggy User",
        diet=payload.diet,
        allergens=payload.allergens,
        city=city,
        lat=lat,
        lng=lng,
        delivery_address=(payload.delivery_address or "").strip() or default_addr,
        budget=payload.budget,
        preferences={},
        is_eval_user=False,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    token = create_access_token(user.id)
    return AuthResponse(token=token, user=_to_user_out(user))


@router.post(
    "/login",
    response_model=AuthResponse,
    dependencies=[Depends(enforce_auth_rate_limit)],
)
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)) -> AuthResponse:
    email_norm = payload.email.strip().lower()
    user = await db.scalar(select(User).where(User.email == email_norm))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    token = create_access_token(user.id)
    return AuthResponse(token=token, user=_to_user_out(user))


@router.get("/me", response_model=UserOut)
async def get_me(current_user: User = Depends(get_current_user)) -> UserOut:
    return _to_user_out(current_user)


@router.patch("/me", response_model=UserOut)
async def update_me(
    payload: UserUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserOut:
    if payload.name is not None:
        current_user.name = payload.name.strip() or current_user.name
    if payload.diet is not None:
        current_user.diet = payload.diet
    if payload.allergens is not None:
        current_user.allergens = payload.allergens
    if payload.city is not None:
        city, lat, lng, default_addr = resolve_city_defaults(payload.city)
        current_user.city = city
        current_user.lat = lat
        current_user.lng = lng
        if payload.delivery_address is None:
            current_user.delivery_address = default_addr
    if payload.delivery_address is not None and payload.delivery_address.strip():
        current_user.delivery_address = payload.delivery_address.strip()
    if "budget" in payload.model_fields_set:
        current_user.budget = payload.budget

    await db.commit()
    await db.refresh(current_user)
    return _to_user_out(current_user)
