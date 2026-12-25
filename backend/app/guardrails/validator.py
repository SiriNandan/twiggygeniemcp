from backend.app.guardrails.allergens import check_allergens
from backend.app.guardrails.diet import is_diet_compatible
from backend.app.models import Dish, Restaurant, User


class GuardrailViolation(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def validate_restaurant_open(restaurant: Restaurant) -> None:
    if not restaurant.is_open:
        raise GuardrailViolation(
            code="RESTAURANT_CLOSED",
            message=f"Restaurant '{restaurant.name}' ({restaurant.id}) is currently closed and cannot accept orders.",
        )


def validate_dish_for_user(user: User, restaurant: Restaurant, dish: Dish) -> None:
    validate_restaurant_open(restaurant)

    if not is_diet_compatible(user.diet, dish.veg_type, dish.jain_friendly):
        raise GuardrailViolation(
            code="DIET_VIOLATION",
            message=(
                f"Dish '{dish.name}' ({dish.id}, veg_type={dish.veg_type}, "
                f"jain_friendly={dish.jain_friendly}) violates user's '{user.diet}' dietary profile."
            ),
        )

    conflicts = check_allergens(dish.allergens, dish.name, user.allergens)
    if conflicts:
        raise GuardrailViolation(
            code="ALLERGEN_CONFLICT",
            message=(
                f"Dish '{dish.name}' ({dish.id}) contains declared allergen(s): "
                f"{', '.join(conflicts)}."
            ),
        )
