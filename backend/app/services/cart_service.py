from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.guardrails.validator import (
    GuardrailViolation,
    validate_dish_for_user,
)
from backend.app.models import Cart, CartItem, Dish, Restaurant, User, utcnow
from backend.app.services.eta import calculate_eta_minutes


class CommerceError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def compute_fees(subtotal: int) -> tuple[int, int, int]:
    """Return (delivery_fee, taxes, total_amount) in INR."""
    if subtotal <= 0:
        return 0, 0, 0
    delivery_fee = 0 if subtotal >= 500 else 29
    taxes = round(subtotal * 0.05)
    return delivery_fee, taxes, subtotal + delivery_fee + taxes


async def _get_or_create_cart(db: AsyncSession, user_id: str) -> Cart:
    cart = await db.scalar(select(Cart).where(Cart.user_id == user_id))
    if cart is None:
        try:
            async with db.begin_nested():
                cart = Cart(user_id=user_id, restaurant_id=None, version=1)
                db.add(cart)
                await db.flush()
        except IntegrityError:
            cart = await db.scalar(select(Cart).where(Cart.user_id == user_id))
            assert cart is not None
    return cart


async def _serialize_cart(db: AsyncSession, user: User, cart: Cart) -> dict[str, Any]:
    rows = list(
        (
            await db.execute(
                select(CartItem, Dish)
                .join(Dish, CartItem.dish_id == Dish.id)
                .where(CartItem.cart_id == cart.id)
                .order_by(CartItem.id.asc())
            )
        ).all()
    )
    if not rows:
        return {
            "cart_id": cart.id,
            "version": cart.version,
            "restaurant": None,
            "items": [],
            "subtotal": 0,
            "delivery_fee": 0,
            "taxes": 0,
            "estimated_total": 0,
            "eta_minutes": None,
        }

    restaurant = (
        await db.get(Restaurant, cart.restaurant_id) if cart.restaurant_id else None
    )
    items: list[dict[str, Any]] = []
    subtotal = 0
    max_prep = 10
    for item, dish in rows:
        line_total = dish.price * item.quantity
        subtotal += line_total
        max_prep = max(max_prep, dish.prep_minutes)
        items.append(
            {
                "dish_id": dish.id,
                "name": dish.name,
                "veg_type": dish.veg_type,
                "jain_friendly": dish.jain_friendly,
                "spice_level": dish.spice_level,
                "allergens": list(dish.allergens or []),
                "unit_price": dish.price,
                "quantity": item.quantity,
                "line_total": line_total,
            }
        )

    delivery_fee, taxes, total = compute_fees(subtotal)
    eta_minutes = (
        calculate_eta_minutes(
            user.lat, user.lng, restaurant.lat, restaurant.lng, max_prep
        )
        if restaurant is not None
        else None
    )
    return {
        "cart_id": cart.id,
        "version": cart.version,
        "restaurant": (
            {
                "id": restaurant.id,
                "name": restaurant.name,
                "city": restaurant.city,
                "cuisine": restaurant.cuisine,
                "is_open": restaurant.is_open,
            }
            if restaurant
            else None
        ),
        "items": items,
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "taxes": taxes,
        "estimated_total": total,
        "eta_minutes": eta_minutes,
    }


async def view_cart_service(db: AsyncSession, user: User) -> dict[str, Any]:
    cart = await _get_or_create_cart(db, user.id)
    await db.commit()
    return await _serialize_cart(db, user, cart)


async def clear_cart_service(db: AsyncSession, user: User) -> dict[str, Any]:
    cart = await _get_or_create_cart(db, user.id)
    await db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
    cart.restaurant_id = None
    cart.version += 1
    cart.updated_at = utcnow()
    await db.commit()
    return await _serialize_cart(db, user, cart)


async def add_to_cart_service(
    db: AsyncSession,
    user: User,
    dish_id: str,
    quantity: int = 1,
    replace_cart: bool = False,
    set_quantity: bool = False,
) -> dict[str, Any]:
    did = (dish_id or "").strip().upper()
    dish = await db.get(Dish, did)
    if dish is None:
        raise CommerceError("DISH_NOT_FOUND", f"Dish '{dish_id}' not found.", 404)

    restaurant = await db.get(Restaurant, dish.restaurant_id)
    if restaurant is None:
        raise CommerceError(
            "RESTAURANT_NOT_FOUND",
            f"Restaurant '{dish.restaurant_id}' not found.",
            404,
        )

    cart = await _get_or_create_cart(db, user.id)

    # Removing an item via quantity == 0
    if quantity == 0:
        existing = await db.scalar(
            select(CartItem).where(
                CartItem.cart_id == cart.id, CartItem.dish_id == dish.id
            )
        )
        if existing is not None:
            await db.delete(existing)
            await db.flush()
            remaining = list(
                (
                    await db.scalars(
                        select(CartItem).where(CartItem.cart_id == cart.id)
                    )
                ).all()
            )
            if not remaining:
                cart.restaurant_id = None
            cart.version += 1
            cart.updated_at = utcnow()
            await db.commit()
        return await _serialize_cart(db, user, cart)

    if quantity < 0:
        raise CommerceError("INVALID_QUANTITY", "Quantity cannot be negative.", 400)

    # Deterministic backend guardrails BEFORE touching cart
    try:
        validate_dish_for_user(user, restaurant, dish)
    except GuardrailViolation as exc:
        raise CommerceError(exc.code, exc.message, 400) from exc

    existing_items = list(
        (await db.scalars(select(CartItem).where(CartItem.cart_id == cart.id))).all()
    )
    if existing_items and cart.restaurant_id and cart.restaurant_id != restaurant.id:
        if not replace_cart:
            raise CommerceError(
                "DIFFERENT_RESTAURANT_IN_CART",
                (
                    f"Your cart currently has items from restaurant '{cart.restaurant_id}'. "
                    f"Pass replace_cart=true to clear the cart and switch to '{restaurant.name}' ({restaurant.id})."
                ),
                409,
            )
        await db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
        await db.flush()
        existing_items = []

    cart.restaurant_id = restaurant.id
    target_item = next((it for it in existing_items if it.dish_id == dish.id), None)
    if target_item is None:
        try:
            async with db.begin_nested():
                db.add(CartItem(cart_id=cart.id, dish_id=dish.id, quantity=quantity))
                await db.flush()
        except IntegrityError:
            concurrent_item = await db.scalar(
                select(CartItem).where(
                    CartItem.cart_id == cart.id, CartItem.dish_id == dish.id
                )
            )
            if concurrent_item is not None:
                concurrent_item.quantity = (
                    quantity if set_quantity else (concurrent_item.quantity + quantity)
                )
    else:
        target_item.quantity = quantity if set_quantity else (target_item.quantity + quantity)

    cart.version += 1
    cart.updated_at = utcnow()
    await db.commit()
    return await _serialize_cart(db, user, cart)
