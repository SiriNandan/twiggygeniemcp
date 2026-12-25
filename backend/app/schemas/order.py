from pydantic import BaseModel

from backend.app.schemas.cart import CartItemOut, CartRestaurantOut


class PlaceOrderRequest(BaseModel):
    confirmation_id: str
    high_value_confirmed: bool = False


class OrderPreviewResponse(BaseModel):
    confirmation_id: str
    expires_at: str
    restaurant: CartRestaurantOut | None = None
    items: list[CartItemOut]
    subtotal: int
    delivery_fee: int
    taxes: int
    total_amount: int
    eta_minutes: int | None = None
    delivery_address: str
    requires_high_value_confirm: bool
    budget_limit: int | None = None
    budget_exceeded: bool
    warnings: list[str]


class OrderRestaurantOut(BaseModel):
    id: str
    name: str | None = None
    city: str | None = None
    cuisine: str | None = None


class OrderItemOut(BaseModel):
    dish_id: str
    name: str
    unit_price: int
    quantity: int
    line_total: int


class OrderResponse(BaseModel):
    id: str
    user_id: str
    restaurant: OrderRestaurantOut
    status: str
    lifecycle: list[str]
    can_cancel: bool
    items: list[OrderItemOut]
    subtotal: int
    delivery_fee: int
    taxes: int
    total_amount: int
    eta_minutes: int
    remaining_eta_minutes: int
    delivery_address: str
    created_at: str
    updated_at: str
