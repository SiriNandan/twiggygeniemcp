from pydantic import BaseModel


class MatchingDishPreviewOut(BaseModel):
    id: str
    name: str
    price: int
    spice_level: int
    eta_minutes: int
    rating: float
    allergens: list[str] = []


class RestaurantOut(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    distance_km: float
    eta_minutes: int
    min_dish_price: int | None = None
    matching_dishes_preview: list[MatchingDishPreviewOut] = []


class RestaurantSearchResponse(BaseModel):
    restaurants: list[RestaurantOut]
    total_found: int
    empty_reason: str | None = None
    suggestion: str | None = None


class MenuRestaurantOut(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    distance_km: float
    eta_minutes: int


class DishOut(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    eta_minutes: int
    rating: float
    eligible: bool = True
    ineligible_reason: str | None = None


class MenuResponse(BaseModel):
    restaurant: MenuRestaurantOut
    dishes: list[DishOut]
