SUPPORTED_DIETS = ("veg", "jain", "eggetarian", "nonveg")


def normalize_diet(diet: str) -> str:
    cleaned = (diet or "").strip().lower().replace("-", "").replace("_", "")
    if cleaned == "vegetarian":
        return "veg"
    if cleaned in ("egg", "eggetarian"):
        return "eggetarian"
    if cleaned in ("nonvegetarian", "nonveg"):
        return "nonveg"
    return cleaned


def is_diet_compatible(user_diet: str, dish_veg_type: str, dish_jain_friendly: bool) -> bool:
    diet = normalize_diet(user_diet)
    veg_type = (dish_veg_type or "").strip().lower()

    if diet == "jain":
        return veg_type == "veg" and bool(dish_jain_friendly)
    if diet == "veg":
        return veg_type == "veg"
    if diet == "eggetarian":
        return veg_type in ("veg", "egg")
    if diet == "nonveg":
        return veg_type in ("veg", "egg", "nonveg")
    return False
