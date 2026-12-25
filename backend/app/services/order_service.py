from datetime import datetime, timedelta, timezone
import secrets
from typing import Any

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.config import get_settings
from backend.app.guardrails.validator import GuardrailViolation, validate_dish_for_user
from backend.app.models import (
    Cart,
    CartItem,
    Dish,
    Order,
    OrderConfirmation,
    OrderItem,
    Restaurant,
    User,
    utcnow,
)
from backend.app.services.cart_service import CommerceError, _get_or_create_cart, _serialize_cart

ORDER_STAGES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
CANCELLABLE_STAGES = {"PLACED", "ACCEPTED"}
CONFIRMATION_TTL_MINUTES = 10
HIGH_VALUE_THRESHOLD_INR = 2000


def ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def compute_simulated_status(order: Order) -> str:
    if order.status in ("CANCELLED", "DELIVERED"):
        return order.status
    step_seconds = max(1, get_settings().order_sim_step_seconds)
    elapsed = max(0.0, (utcnow() - ensure_utc(order.created_at)).total_seconds())
    stage_idx = min(len(ORDER_STAGES) - 1, int(elapsed // step_seconds))
    current_idx = ORDER_STAGES.index(order.status) if order.status in ORDER_STAGES else 0
    return ORDER_STAGES[max(current_idx, stage_idx)]


async def _refresh_and_serialize_order(
    db: AsyncSession, order: Order
) -> dict[str, Any]:
    new_status = compute_simulated_status(order)
    if new_status != order.status:
        order.status = new_status
        order.updated_at = utcnow()
        await db.commit()
        await db.refresh(order)

    restaurant = await db.get(Restaurant, order.restaurant_id)
    items = list(
        (
            await db.scalars(
                select(OrderItem)
                .where(OrderItem.order_id == order.id)
                .order_by(OrderItem.id.asc())
            )
        ).all()
    )
    stage_idx = ORDER_STAGES.index(order.status) if order.status in ORDER_STAGES else -1
    remaining_ratio = (
        max(0.0, (len(ORDER_STAGES) - 1 - stage_idx) / (len(ORDER_STAGES) - 1))
        if stage_idx >= 0
        else 0.0
    )

    return {
        "id": order.id,
        "user_id": order.user_id,
        "restaurant": (
            {
                "id": restaurant.id,
                "name": restaurant.name,
                "city": restaurant.city,
                "cuisine": restaurant.cuisine,
            }
            if restaurant
            else {"id": order.restaurant_id}
        ),
        "status": order.status,
        "lifecycle": ORDER_STAGES,
        "can_cancel": order.status in CANCELLABLE_STAGES,
        "items": [
            {
                "dish_id": it.dish_id,
                "name": it.dish_name,
                "unit_price": it.unit_price,
                "quantity": it.quantity,
                "line_total": it.unit_price * it.quantity,
            }
            for it in items
        ],
        "subtotal": order.subtotal,
        "delivery_fee": order.delivery_fee,
        "taxes": order.taxes,
        "total_amount": order.total_amount,
        "eta_minutes": order.eta_minutes,
        "remaining_eta_minutes": round(order.eta_minutes * remaining_ratio),
        "delivery_address": order.delivery_address,
        "created_at": ensure_utc(order.created_at).isoformat(),
        "updated_at": ensure_utc(order.updated_at).isoformat(),
    }


async def preview_order_service(db: AsyncSession, user: User) -> dict[str, Any]:
    cart = await _get_or_create_cart(db, user.id)
    cart_data = await _serialize_cart(db, user, cart)
    if not cart_data["items"] or not cart.restaurant_id:
        raise CommerceError("CART_EMPTY", "Your cart is empty. Add dishes before previewing.", 400)

    restaurant = await db.get(Restaurant, cart.restaurant_id)
    if restaurant is None:
        raise CommerceError("RESTAURANT_NOT_FOUND", "Restaurant not found.", 404)

    # Re-validate every item deterministically at preview time
    for item in cart_data["items"]:
        dish = await db.get(Dish, item["dish_id"])
        if dish is None:
            raise CommerceError("DISH_NOT_FOUND", f"Dish '{item['dish_id']}' not found.", 404)
        try:
            validate_dish_for_user(user, restaurant, dish)
        except GuardrailViolation as exc:
            raise CommerceError(exc.code, exc.message, 400) from exc

    total = cart_data["estimated_total"]
    requires_high_value = total > HIGH_VALUE_THRESHOLD_INR
    budget_limit = user.budget
    budget_exceeded = bool(budget_limit is not None and total > budget_limit)

    now = utcnow()
    expires_at = now + timedelta(minutes=CONFIRMATION_TTL_MINUTES)
    conf_id = f"conf_{secrets.token_urlsafe(18)}"

    snapshot = {
        "restaurant": cart_data["restaurant"],
        "items": cart_data["items"],
        "subtotal": cart_data["subtotal"],
        "delivery_fee": cart_data["delivery_fee"],
        "taxes": cart_data["taxes"],
        "total_amount": total,
        "eta_minutes": cart_data["eta_minutes"],
    }

    conf = OrderConfirmation(
        id=conf_id,
        user_id=user.id,
        cart_id=cart.id,
        cart_version=cart.version,
        cart_snapshot=snapshot,
        total_amount=total,
        requires_high_value_confirm=requires_high_value,
        high_value_confirmed=False,
        expires_at=expires_at,
        used_at=None,
    )
    db.add(conf)
    await db.commit()

    warnings: list[str] = []
    if requires_high_value:
        warnings.append(
            f"Order total Rs. {total} exceeds Rs. {HIGH_VALUE_THRESHOLD_INR}. "
            "Ask the user for explicit high-value confirmation and pass high_value_confirmed=true."
        )
    if budget_exceeded:
        warnings.append(
            f"Order total Rs. {total} exceeds user's stated budget of Rs. {budget_limit}."
        )

    return {
        "confirmation_id": conf_id,
        "expires_at": expires_at.isoformat(),
        "restaurant": cart_data["restaurant"],
        "items": cart_data["items"],
        "subtotal": cart_data["subtotal"],
        "delivery_fee": cart_data["delivery_fee"],
        "taxes": cart_data["taxes"],
        "total_amount": total,
        "eta_minutes": cart_data["eta_minutes"],
        "delivery_address": user.delivery_address,
        "requires_high_value_confirm": requires_high_value,
        "budget_limit": budget_limit,
        "budget_exceeded": budget_exceeded,
        "warnings": warnings,
    }


async def place_order_service(
    db: AsyncSession,
    user: User,
    confirmation_id: str,
    high_value_confirmed: bool = False,
) -> dict[str, Any]:
    cid = (confirmation_id or "").strip()
    if not cid:
        raise CommerceError(
            "MISSING_CONFIRMATION_ID",
            "A valid confirmation_id from preview_order is required.",
            400,
        )

    conf = await db.scalar(
        select(OrderConfirmation).where(
            OrderConfirmation.id == cid, OrderConfirmation.user_id == user.id
        )
    )
    if conf is None:
        raise CommerceError(
            "INVALID_CONFIRMATION",
            "Confirmation ID is invalid or does not belong to this user.",
            400,
        )

    if conf.used_at is not None:
        raise CommerceError(
            "CONFIRMATION_ALREADY_USED",
            "This confirmation ID has already been used.",
            409,
        )

    now = utcnow()
    if ensure_utc(conf.expires_at) <= now:
        raise CommerceError(
            "CONFIRMATION_EXPIRED",
            "Confirmation ID has expired. Call preview_order again.",
            409,
        )

    if conf.requires_high_value_confirm and not high_value_confirmed:
        raise CommerceError(
            "HIGH_VALUE_CONFIRMATION_REQUIRED",
            (
                f"Order total Rs. {conf.total_amount} exceeds Rs. {HIGH_VALUE_THRESHOLD_INR}. "
                "Explicit high-value user confirmation (high_value_confirmed=true) is required."
            ),
            409,
        )

    # Claim confirmation_id atomically FIRST so concurrent duplicate place_order calls
    # deterministically fail with CONFIRMATION_ALREADY_USED; roll back if later checks fail.
    claim = await db.execute(
        update(OrderConfirmation)
        .where(
            OrderConfirmation.id == cid,
            OrderConfirmation.user_id == user.id,
            OrderConfirmation.used_at.is_(None),
        )
        .values(used_at=now, high_value_confirmed=bool(high_value_confirmed))
        .execution_options(synchronize_session=False)
    )
    if (claim.rowcount or 0) != 1:
        await db.rollback()
        raise CommerceError(
            "CONFIRMATION_ALREADY_USED",
            "This confirmation ID has already been used.",
            409,
        )

    cart = await db.get(Cart, conf.cart_id)
    if cart is None or cart.user_id != user.id or cart.version != conf.cart_version:
        await db.rollback()
        raise CommerceError(
            "CONFIRMATION_INVALIDATED",
            "Cart changed since preview_order was called. Call preview_order again.",
            409,
        )

    cart_data = await _serialize_cart(db, user, cart)
    if not cart_data["items"] or not cart.restaurant_id:
        await db.rollback()
        raise CommerceError("CART_EMPTY", "Cart is empty.", 409)

    restaurant = await db.get(Restaurant, cart.restaurant_id)
    if restaurant is None:
        await db.rollback()
        raise CommerceError("RESTAURANT_NOT_FOUND", "Restaurant not found.", 404)

    for item in cart_data["items"]:
        dish = await db.get(Dish, item["dish_id"])
        if dish is None:
            await db.rollback()
            raise CommerceError("DISH_NOT_FOUND", f"Dish '{item['dish_id']}' not found.", 404)
        try:
            validate_dish_for_user(user, restaurant, dish)
        except GuardrailViolation as exc:
            await db.rollback()
            raise CommerceError(exc.code, exc.message, 400) from exc

    order_id = f"ORD-{secrets.token_hex(4).upper()}"
    order = Order(
        id=order_id,
        user_id=user.id,
        restaurant_id=restaurant.id,
        confirmation_id=conf.id,
        status="PLACED",
        subtotal=cart_data["subtotal"],
        delivery_fee=cart_data["delivery_fee"],
        taxes=cart_data["taxes"],
        total_amount=cart_data["estimated_total"],
        eta_minutes=cart_data["eta_minutes"] or 30,
        # Address invariant: strictly from authenticated user's DB profile
        delivery_address=user.delivery_address,
    )
    db.add(order)
    await db.flush()

    for item in cart_data["items"]:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=item["dish_id"],
                dish_name=item["name"],
                unit_price=item["unit_price"],
                quantity=item["quantity"],
            )
        )

    # Atomically verify cart version did not mutate concurrently under READ COMMITTED
    cart_bump = await db.execute(
        update(Cart)
        .where(Cart.id == cart.id, Cart.version == conf.cart_version)
        .values(restaurant_id=None, version=conf.cart_version + 1, updated_at=now)
        .execution_options(synchronize_session=False)
    )
    if (cart_bump.rowcount or 0) != 1:
        await db.rollback()
        raise CommerceError(
            "CONFIRMATION_INVALIDATED",
            "Cart changed concurrently while placing order. Call preview_order again.",
            409,
        )
    await db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))

    # Update preference memory (G2)
    prefs = dict(user.preferences or {})
    fav_rests = list(prefs.get("favorite_restaurants", []))
    if restaurant.id not in fav_rests:
        fav_rests.insert(0, restaurant.id)
    prefs["favorite_restaurants"] = fav_rests[:5]
    recent_dishes = [it["name"] for it in cart_data["items"]]
    prefs["last_order"] = {
        "order_id": order.id,
        "restaurant_id": restaurant.id,
        "restaurant_name": restaurant.name,
        "dishes": recent_dishes,
        "total_amount": order.total_amount,
    }
    user.preferences = prefs

    await db.commit()
    await db.refresh(order)
    return await _refresh_and_serialize_order(db, order)


async def list_orders_service(db: AsyncSession, user: User) -> dict[str, Any]:
    orders = list(
        (
            await db.scalars(
                select(Order)
                .where(Order.user_id == user.id)
                .order_by(Order.created_at.desc())
            )
        ).all()
    )
    out = [await _refresh_and_serialize_order(db, o) for o in orders]
    return {"orders": out}


async def track_order_service(
    db: AsyncSession, user: User, order_id: str
) -> dict[str, Any]:
    oid = (order_id or "").strip()
    order = await db.scalar(
        select(Order).where(Order.id == oid, Order.user_id == user.id)
    )
    if order is None:
        raise CommerceError("ORDER_NOT_FOUND", f"Order '{order_id}' not found.", 404)
    return await _refresh_and_serialize_order(db, order)


async def cancel_order_service(
    db: AsyncSession, user: User, order_id: str
) -> dict[str, Any]:
    oid = (order_id or "").strip()
    order = await db.scalar(
        select(Order).where(Order.id == oid, Order.user_id == user.id)
    )
    if order is None:
        raise CommerceError("ORDER_NOT_FOUND", f"Order '{order_id}' not found.", 404)

    current_status = compute_simulated_status(order)
    if current_status not in CANCELLABLE_STAGES:
        raise CommerceError(
            "ORDER_NOT_CANCELLABLE",
            f"Order '{order.id}' cannot be cancelled once it reaches '{current_status}'.",
            409,
        )

    order.status = "CANCELLED"
    order.updated_at = utcnow()
    await db.commit()
    await db.refresh(order)
    return await _refresh_and_serialize_order(db, order)
