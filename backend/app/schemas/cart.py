from pydantic import BaseModel, Field


class AddCartItemRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=0, le=50)
    replace_cart: bool = False
    set_quantity: bool = False


class CartRestaurantOut(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    is_open: bool


class CartItemOut(BaseModel):
    dish_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    unit_price: int
    quantity: int
    line_total: int


class CartResponse(BaseModel):
    cart_id: str
    version: int
    restaurant: CartRestaurantOut | None = None
    items: list[CartItemOut]
    subtotal: int
    delivery_fee: int
    taxes: int
    estimated_total: int
    eta_minutes: int | None = None
