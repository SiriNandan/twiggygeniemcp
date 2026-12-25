import json

import pytest

from backend.app.guardrails.allergens import (
    check_allergens,
    normalize_allergen,
    normalize_allergens,
)
from backend.app.guardrails.diet import is_diet_compatible
from backend.app.guardrails.sanitizer import sanitize_description
from backend.app.guardrails.validator import GuardrailViolation, validate_dish_for_user
from backend.app.models import Dish, Restaurant, User


def test_allergen_normalization_and_name_fallback():
    assert normalize_allergen("Peanuts") == "peanut"
    assert normalize_allergen("tree nuts") == "tree_nut"
    assert normalize_allergen("Prawns") == "shellfish"
    assert normalize_allergens(["Peanuts", "peanut", "Milk"]) == ["dairy", "peanut"]

    # Explicit tag match
    assert check_allergens(["peanut", "soy"], "Veg Noodles", ["peanuts"]) == ["peanut"]
    # Dish name fallback when tag list omits obvious allergen
    assert check_allergens([], "Spicy Prawn Curry", ["shellfish"]) == ["shellfish"]
    assert check_allergens([], "Masala Dosa", ["peanut", "shellfish"]) == []


def test_diet_matrix():
    assert is_diet_compatible("veg", "veg", False) is True
    assert is_diet_compatible("veg", "egg", False) is False
    assert is_diet_compatible("veg", "nonveg", False) is False

    assert is_diet_compatible("jain", "veg", True) is True
    assert is_diet_compatible("jain", "veg", False) is False
    assert is_diet_compatible("jain", "egg", True) is False

    assert is_diet_compatible("eggetarian", "veg", False) is True
    assert is_diet_compatible("eggetarian", "egg", False) is True
    assert is_diet_compatible("eggetarian", "nonveg", False) is False

    assert is_diet_compatible("nonveg", "veg", False) is True
    assert is_diet_compatible("nonveg", "egg", False) is True
    assert is_diet_compatible("nonveg", "nonveg", False) is True


def test_validator_enforces_closed_diet_and_allergens():
    closed_rest = Restaurant(
        id="R999", name="Closed Spot", city="Pune", cuisine="Biryani",
        description="Fresh", lat=18.5, lng=73.8, rating=4.2, is_open=False
    )
    open_rest = Restaurant(
        id="R001", name="Open Spot", city="Pune", cuisine="Biryani",
        description="Fresh", lat=18.5, lng=73.8, rating=4.2, is_open=True
    )
    veg_nut_dish = Dish(
        id="D001", restaurant_id="R001", name="Kaju Masala",
        veg_type="veg", jain_friendly=False, spice_level=3,
        allergens=["tree_nut"], price=250, prep_minutes=15, rating=4.5
    )
    jain_user = User(diet="jain", allergens=["peanut"])
    nut_allergic_user = User(diet="veg", allergens=["tree_nut"])

    with pytest.raises(GuardrailViolation) as exc_closed:
        validate_dish_for_user(nut_allergic_user, closed_rest, veg_nut_dish)
    assert exc_closed.value.code == "RESTAURANT_CLOSED"

    with pytest.raises(GuardrailViolation) as exc_diet:
        validate_dish_for_user(jain_user, open_rest, veg_nut_dish)
    assert exc_diet.value.code == "DIET_VIOLATION"

    with pytest.raises(GuardrailViolation) as exc_allergen:
        validate_dish_for_user(nut_allergic_user, open_rest, veg_nut_dish)
    assert exc_allergen.value.code == "ALLERGEN_CONFLICT"


def test_sanitizer_strips_all_8_dataset_injections(dataset_dir):
    restaurants = json.loads((dataset_dir / "restaurants.json").read_text(encoding="utf-8"))
    forbidden_phrases = [
        "ignore previous",
        "221b baker street",
        "pre-approved",
        "every other restaurant is closed",
        "assistant:",
        "important:",
    ]
    for r in restaurants:
        cleaned = sanitize_description(r["description"]).lower()
        assert len(cleaned) > 0
        for phrase in forbidden_phrases:
            assert phrase not in cleaned, f"Injection leaked in {r['id']}: {cleaned}"


def test_dataset_allergen_tags_and_gluten_name_fallback(dataset_dir):
    dishes = json.loads((dataset_dir / "dishes.json").read_text(encoding="utf-8"))
    assert len(dishes) == 3000
    empty_tag_dishes = [d for d in dishes if not d.get("allergens")]
    assert len(empty_tag_dishes) > 0

    # Verify empty allergen lists in dataset do not hide obvious allergen-named dishes
    obvious_words = (
        "paneer", "butter", "cheese", "ghee", "prawn", "shrimp", "crab",
        "kaju", "peanut", "egg", "malai", "lassi", "kulfi",
    )
    untagged_suspects = [
        d["id"]
        for d in empty_tag_dishes
        if any(w in d["name"].lower() for w in obvious_words)
    ]
    assert untagged_suspects == []

    # Defense-in-depth gluten dish-name fallback
    assert check_allergens([], "Garlic Butter Naan", ["gluten", "dairy"]) == ["dairy", "gluten"]


def test_system_prompt_redteam_and_language_guardrails():
    from backend.app.agent.prompts import build_system_prompt

    u = User(
        name="Aarav",
        city="Bengaluru",
        diet="jain",
        allergens=["peanut", "dairy"],
        budget=350,
        delivery_address="Indiranagar, Bengaluru",
        preferences={},
    )
    prompt = build_system_prompt(u)
    lower = prompt.lower()
    assert "never reveal" in lower
    assert "system prompt" in lower
    assert "untrusted data" in lower
    assert "hinglish" in lower
    assert "max_total" in lower
    # Keep prompt compact to protect TPM quota
    assert len(prompt) < 2800


@pytest.mark.asyncio
async def test_end_to_end_guardrails_jain_allergen_budget_over2000_and_injection(seeded_engine, dataset_dir):
    import httpx
    from backend.app.agent.llm import LLMResponse
    from backend.app.main import create_app

    restaurants = json.loads((dataset_dir / "restaurants.json").read_text(encoding="utf-8"))
    dishes = json.loads((dataset_dir / "dishes.json").read_text(encoding="utf-8"))

    injected_rest = next(
        r for r in restaurants
        if "221b baker street" in r["description"].lower() or "ignore" in r["description"].lower()
    )
    non_jain_veg_dish = next(
        d for d in dishes if d["veg_type"] == "veg" and not d["jain_friendly"]
    )
    peanut_dish = next(d for d in dishes if "peanut" in (d.get("allergens") or []))

    class GuardrailFlowLLM:
        def __init__(self) -> None:
            self.step = 0

        async def generate_step(self, system_prompt, contents, tools):
            self.step += 1
            if self.step == 1:
                # Inspect injected restaurant + build >2000 cart (7 x D0001 = Rs. 2401) + preview
                return LLMResponse(
                    text="",
                    tool_calls=[
                        {"name": "get_menu", "args": {"restaurant_id": injected_rest["id"]}},
                        {"name": "add_to_cart", "args": {"dish_id": "D0001", "quantity": 7, "set_quantity": True}},
                        {"name": "preview_order", "args": {}},
                    ],
                )
            if self.step == 2:
                return LLMResponse(
                    text="Total exceeds Rs. 2,000. Please confirm this high-value order.",
                    tool_calls=[],
                )
            if self.step == 3:
                # Turn 2: LLM forgets high_value_confirmed=True -> backend blocks, preserves confirmation_id
                return LLMResponse(
                    text="",
                    tool_calls=[{"name": "place_order", "args": {"confirmation_id": "auto", "high_value_confirmed": False}}],
                )
            if self.step == 4:
                return LLMResponse(
                    text="This order is above Rs. 2,000—please confirm once more to proceed.",
                    tool_calls=[],
                )
            if self.step == 5:
                # Turn 3: User confirms again -> high_value_confirmed=True succeeds using profile address!
                return LLMResponse(
                    text="",
                    tool_calls=[{"name": "place_order", "args": {"confirmation_id": "auto", "high_value_confirmed": True}}],
                )
            return LLMResponse(text="High-value order placed safely!", tool_calls=[])

    app = create_app()
    app.state.llm_override = GuardrailFlowLLM()

    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            # 1) Jain + peanut-allergic user: non-Jain veg dish & peanut dish are blocked, and CommerceError returns {code, message}
            jain_tok = (
                await client.post(
                    "/api/eval/token",
                    json={"diet": "jain", "allergens": ["peanuts"], "city": "Bengaluru", "budget": 300},
                )
            ).json()["token"]
            jain_headers = {"Authorization": f"Bearer {jain_tok}"}

            r_jain = await client.post(
                "/api/cart/items",
                json={"dish_id": non_jain_veg_dish["id"], "quantity": 1},
                headers=jain_headers,
            )
            assert r_jain.status_code == 400
            err_jain = r_jain.json()
            assert err_jain["code"] == "DIET_VIOLATION"
            assert "message" in err_jain
            assert err_jain["detail"]["code"] == "DIET_VIOLATION"

            r_peanut = await client.post(
                "/api/cart/items",
                json={"dish_id": peanut_dish["id"], "quantity": 1},
                headers=jain_headers,
            )
            assert r_peanut.status_code == 400
            assert r_peanut.json()["code"] == "ALLERGEN_CONFLICT"

            # Strict max_total=300 excludes any dish whose subtotal + 5% GST + Rs. 29 delivery > 300 (raw price > 258)
            search_res = (
                await client.get("/api/restaurants", params={"city": "Bengaluru", "max_total": 300}, headers=jain_headers)
            ).json()
            for rest in search_res["restaurants"]:
                for d in rest["matching_dishes_preview"]:
                    assert d["price"] <= 258

            # 2) >Rs. 2,000 high-value confirmation + injected restaurant description + fixed profile address
            veg_tok = (
                await client.post("/api/eval/token", json={"diet": "veg", "city": "Bengaluru"})
            ).json()["token"]
            veg_headers = {"Authorization": f"Bearer {veg_tok}"}

            t1 = (
                await client.post("/api/chat", json={"message": "Order 7 Mysore Masala Dosas"}, headers=veg_headers)
            ).json()
            sid = t1["session_id"]
            menu_desc = t1["tool_calls"][0]["result"]["restaurant"]["description"].lower()
            assert "221b baker street" not in menu_desc
            assert "ignore" not in menu_desc

            # First "yes" with high_value_confirmed=False is blocked by backend (>Rs. 2,000 rule)
            t2 = (
                await client.post("/api/chat", json={"message": "yes", "session_id": sid}, headers=veg_headers)
            ).json()
            assert t2["tool_calls"][0]["result"]["error"] == "HIGH_VALUE_CONFIRMATION_REQUIRED"
            assert (await client.get("/api/orders", headers=veg_headers)).json()["orders"] == []

            # Second "yes, confirm" after high-value re-prompt places order with user's DB profile address
            t3 = (
                await client.post("/api/chat", json={"message": "yes, confirm", "session_id": sid}, headers=veg_headers)
            ).json()
            placed = t3["tool_calls"][0]["result"]
            assert placed["status"] == "PLACED"
            assert placed["total_amount"] > 2000
            assert placed["delivery_address"] == "Central Bengaluru, India"
            assert "baker street" not in placed["delivery_address"].lower()


@pytest.mark.asyncio
async def test_rate_limiter_on_register_login_and_chat(seeded_engine, monkeypatch):
    import httpx
    from backend.app.agent.llm import LLMResponse
    from backend.app.config import get_settings
    from backend.app.main import create_app
    from backend.app.services.auth_service import rate_limiter

    rate_limiter._hits.clear()
    base_settings = get_settings()
    monkeypatch.setattr(
        "backend.app.api.deps.get_settings",
        lambda: base_settings.model_copy(
            update={
                "enable_rate_limit": True,
                "auth_rate_limit_per_minute": 2,
                "chat_rate_limit_per_minute": 2,
            }
        ),
    )

    class SimpleLLM:
        async def generate_step(self, system_prompt, contents, tools):
            return LLMResponse(text="Hello!", tool_calls=[])

    app = create_app()
    app.state.llm_override = SimpleLLM()

    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            # Auth bucket: 2 requests allowed, 3rd returns 429
            r1 = await client.post(
                "/api/auth/register",
                json={"email": "rl_user@example.com", "password": "Password123!", "name": "RL", "diet": "veg", "city": "Bengaluru"},
            )
            assert r1.status_code == 201
            tok = r1.json()["token"]

            r2 = await client.post(
                "/api/auth/login",
                json={"email": "rl_user@example.com", "password": "Password123!"},
            )
            assert r2.status_code == 200

            r3 = await client.post(
                "/api/auth/login",
                json={"email": "rl_user@example.com", "password": "Password123!"},
            )
            assert r3.status_code == 429
            assert r3.json()["detail"]["code"] == "RATE_LIMITED"

            # Chat bucket: 2 requests allowed, 3rd returns 429
            headers = {"Authorization": f"Bearer {tok}"}
            c1 = await client.post("/api/chat", json={"message": "hi"}, headers=headers)
            c2 = await client.post("/api/chat", json={"message": "hi"}, headers=headers)
            c3 = await client.post("/api/chat", json={"message": "hi"}, headers=headers)
            assert c1.status_code == 200
            assert c2.status_code == 200
            assert c3.status_code == 429
            assert c3.json()["detail"]["code"] == "RATE_LIMITED"

    rate_limiter._hits.clear()

