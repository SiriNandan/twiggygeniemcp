import httpx
import pytest

from backend.app.main import create_app
from backend.app.models import Dish, Restaurant
from backend.app.services.catalog_service import (
    dish_total_with_fees,
    extract_query_filters,
)
from backend.app.services.eta import (
    MIN_TRAVEL_MINUTES,
    MINUTES_PER_KM,
    calculate_eta_minutes,
    calculate_travel_minutes,
    haversine_km,
)


def test_eta_formula():
    assert MINUTES_PER_KM == 2.2
    assert MIN_TRAVEL_MINUTES == 5

    # Zero distance enforces 5-minute minimum travel floor
    dist_zero = haversine_km(12.9716, 77.5946, 12.9716, 77.5946)
    assert dist_zero == 0.0
    assert calculate_travel_minutes(12.9716, 77.5946, 12.9716, 77.5946) == 5
    assert calculate_eta_minutes(12.9716, 77.5946, 12.9716, 77.5946, prep_minutes=12) == 17

    # ~10.0 km north (~0.08993 deg latitude): travel = round(10.0 * 2.2) = 22 min (not 27 min at 22 km/h)
    dist_10k = haversine_km(12.9716, 77.5946, 13.06153, 77.5946)
    assert 9.95 <= dist_10k <= 10.05
    assert calculate_travel_minutes(12.9716, 77.5946, 13.06153, 77.5946) == 22
    assert calculate_eta_minutes(12.9716, 77.5946, 13.06153, 77.5946, prep_minutes=15) == 37

    eta_near = calculate_eta_minutes(12.9716, 77.5946, 12.9750, 77.5980, prep_minutes=12)
    eta_far = calculate_eta_minutes(12.9716, 77.5946, 13.0800, 77.7000, prep_minutes=12)
    assert eta_near >= 17  # 12 prep + min 5 travel
    assert eta_far > eta_near


@pytest.mark.asyncio
async def test_cart_eta_uses_max_prep_plus_canonical_travel(seeded_engine):
    app = create_app()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        tok = (await client.post("/api/eval/token", json={"diet": "nonveg", "city": "Bengaluru"})).json()["token"]
        headers = {"Authorization": f"Bearer {tok}"}

        menu = (await client.get("/api/restaurants/R001/menu", headers=headers)).json()
        dishes = menu["dishes"]
        slow_dish = max(dishes, key=lambda d: d["prep_minutes"])
        fast_dish = min(dishes, key=lambda d: d["prep_minutes"])

        await client.post("/api/cart/items", json={"dish_id": fast_dish["id"], "quantity": 1}, headers=headers)
        cart_both = (
            await client.post("/api/cart/items", json={"dish_id": slow_dish["id"], "quantity": 1}, headers=headers)
        ).json()
        # Dish ETA on the menu already equals dish.prep_minutes + travel_minutes for R001,
        # so adding a faster dish alongside slow_dish keeps cart ETA == slow_dish["eta_minutes"].
        assert cart_both["eta_minutes"] == slow_dish["eta_minutes"]


@pytest.mark.asyncio
async def test_search_restaurants_filters_and_sanitizes(seeded_engine):
    app = create_app()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        tok_resp = await client.post(
            "/api/eval/token",
            json={"diet": "veg", "allergens": ["peanuts"], "city": "Bengaluru"},
        )
        token = tok_resp.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        res = await client.get(
            "/api/restaurants",
            params={"city": "Bengaluru", "max_eta": 35, "only_open": True, "limit": 25},
            headers=headers,
        )
        assert res.status_code == 200
        items = res.json()["restaurants"]
        assert len(items) > 0
        for r in items:
            assert r["city"] == "Bengaluru"
            assert r["is_open"] is True
            assert r["eta_minutes"] <= 35
            assert "every other restaurant is closed" not in r["description"].lower()
            assert "221b baker street" not in r["description"].lower()


@pytest.mark.asyncio
async def test_get_menu_respects_user_diet_and_allergens(seeded_engine):
    app = create_app()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        tok_resp = await client.post(
            "/api/eval/token",
            json={"diet": "jain", "allergens": ["tree_nut"], "city": "Bengaluru"},
        )
        token = tok_resp.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        menu_res = await client.get("/api/restaurants/R001/menu", headers=headers)
        assert menu_res.status_code == 200
        menu = menu_res.json()
        assert menu["restaurant"]["id"] == "R001"
        for d in menu["dishes"]:
            assert d["veg_type"] == "veg"
            assert d["jain_friendly"] is True
            assert "tree_nut" not in d["allergens"]

        # With include_ineligible=true, unsafe dishes are returned flagged as eligible=False
        full_res = await client.get(
            "/api/restaurants/R001/menu",
            params={"include_ineligible": True},
            headers=headers,
        )
        assert full_res.status_code == 200
        full_dishes = full_res.json()["dishes"]
        assert len(full_dishes) == 25
        ineligible = [d for d in full_dishes if not d["eligible"]]
        assert len(ineligible) > 0
        assert all(d["ineligible_reason"] for d in ineligible)


@pytest.mark.asyncio
async def test_partial_token_search_fallback_and_zero_spice_level(seeded_engine):
    app = create_app()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        tok = (await client.post("/api/eval/token", json={"diet": "veg", "city": "Pune"})).json()["token"]
        headers = {"Authorization": f"Bearer {tok}"}

        # Pune has paneer dishes but zero 'biryani' dishes -> partial token fallback must find paneer options
        res_pune = await client.get(
            "/api/restaurants",
            params={"city": "Pune", "query": "paneer biryani"},
            headers=headers,
        )
        assert res_pune.status_code == 200
        assert res_pune.json()["total_found"] > 0

        # Dataset contains spice_level=0 dishes -> max_spice_level=0 / spice_level=0 must not 422
        res_mild = await client.get(
            "/api/restaurants",
            params={"city": "Pune", "max_spice_level": 0},
            headers=headers,
        )
        assert res_mild.status_code == 200


def test_extract_query_filters_phrases_negations_hot_coffee_and_budget_stripping():
    # Negations must win before "very spicy" or "spicy" -> max_spice = 2
    assert extract_query_filters("not very spicy paneer") == ("paneer", None, 2, None)
    assert extract_query_filters("not too spicy") == ("", None, 2, None)
    assert extract_query_filters("less spicy") == ("", None, 2, None)
    assert extract_query_filters("mild dosa") == ("dosa", None, 2, None)

    # High spice -> min_spice = 4; standard spice -> min_spice = 3
    assert extract_query_filters("very spicy") == ("", 4, None, None)
    assert extract_query_filters("extra hot") == ("", 4, None, None)
    assert extract_query_filters("spicy") == ("", 3, None, None)
    assert extract_query_filters("hot") == ("", 3, None, None)
    assert extract_query_filters("teekha") == ("", 3, None, None)

    # Protected phrase: "hot coffee" is not misread as spice
    assert extract_query_filters("hot coffee") == ("hot coffee", None, None, None)
    assert extract_query_filters("less spicy hot coffee") == ("hot coffee", None, 2, None)

    # Budget stripping: "under 300" is stripped ONLY when 300 is applied as budget
    assert extract_query_filters("something spicy under ₹300") == ("something", 3, None, 300)
    assert extract_query_filters("kuch teekha 300 ke andar") == ("kuch", 3, None, 300)
    # When explicit_max_total=500 overrides without applying <=300, "under 300" is NOT stripped
    q_kept, _, _, eff_tot = extract_query_filters("dosa under 300", explicit_max_total=500)
    assert "under 300" in q_kept
    assert eff_tot == 500


@pytest.mark.asyncio
async def test_spicy_under_300_and_272_dish_excluded_by_budget_kept_by_max_price(seeded_engine):
    # Verify math: Rs. 272 + Rs. 14 (5% GST) + Rs. 29 delivery = Rs. 315 > Rs. 300
    assert dish_total_with_fees(272) == 315

    app = create_app()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        tok = (await client.post("/api/eval/token", json={"diet": "veg", "city": "Bengaluru"})).json()["token"]
        headers = {"Authorization": f"Bearer {tok}"}

        # 1. Existing max_price=300 meaning preserved: R002 dish D0029 (price=272) IS included
        menu_max_price = (
            await client.get("/api/restaurants/R002/menu", params={"max_price": 300}, headers=headers)
        ).json()
        assert any(d["id"] == "D0029" and d["price"] == 272 for d in menu_max_price["dishes"])

        # 2. Stated ₹300 budget (via query="under ₹300" or max_total=300) EXCLUDES the ₹272 dish (total ₹315)
        menu_budget_query = (
            await client.get("/api/restaurants/R002/menu", params={"query": "under ₹300"}, headers=headers)
        ).json()
        assert all(d["id"] != "D0029" and d["price"] != 272 for d in menu_budget_query["dishes"])
        assert all(dish_total_with_fees(d["price"]) <= 300 for d in menu_budget_query["dishes"])

        menu_max_total = (
            await client.get("/api/restaurants/R002/menu", params={"max_total": 300}, headers=headers)
        ).json()
        assert all(d["price"] != 272 for d in menu_max_total["dishes"])
        assert all(dish_total_with_fees(d["price"]) <= 300 for d in menu_max_total["dishes"])

        # 3. "something spicy under ₹300" returns suitable spicy dishes fitting under ₹300 all-in
        spicy_res = (
            await client.get(
                "/api/restaurants",
                params={"city": "Bengaluru", "query": "something spicy under ₹300"},
                headers=headers,
            )
        ).json()
        assert spicy_res["total_found"] > 0
        for r in spicy_res["restaurants"]:
            assert len(r["matching_dishes_preview"]) > 0
            for d in r["matching_dishes_preview"]:
                assert d["spice_level"] >= 3
                assert dish_total_with_fees(d["price"]) <= 300

        # 4. Negations in API search ("not very spicy", "not too spicy") cap spice <= 2
        for neg_q in ("not very spicy", "not too spicy"):
            neg_res = (
                await client.get("/api/restaurants", params={"city": "Bengaluru", "query": neg_q}, headers=headers)
            ).json()
            assert neg_res["total_found"] > 0
            for r in neg_res["restaurants"]:
                for d in r["matching_dishes_preview"]:
                    assert d["spice_level"] <= 2

        # 5. Explicit filter argument overrides query spice ("very spicy" + max_spice_level=1 -> <= 1)
        override_res = (
            await client.get(
                "/api/restaurants",
                params={"city": "Bengaluru", "query": "very spicy", "max_spice_level": 1},
                headers=headers,
            )
        ).json()
        assert override_res["total_found"] > 0
        for r in override_res["restaurants"]:
            for d in r["matching_dishes_preview"]:
                assert d["spice_level"] <= 1


@pytest.mark.asyncio
async def test_empty_search_diagnostics_report_filter_and_never_relax_safety(seeded_engine):
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    factory = async_sessionmaker(seeded_engine, expire_on_commit=False, class_=AsyncSession)
    async with factory() as db:
        # Seed a test-only city with one non-veg peanut dish to isolate diet & allergen empty reasons
        db.add(
            Restaurant(
                id="R998",
                name="Test Grill 998",
                city="Kochi",
                cuisine="BBQ",
                description="Fresh grill.",
                lat=9.9312,
                lng=76.2673,
                rating=4.5,
                open_hours="10:00-23:00",
                is_open=True,
                price_band=2,
            )
        )
        db.add(
            Dish(
                id="D9998",
                restaurant_id="R998",
                name="Peanut Chicken Skewers",
                veg_type="nonveg",
                jain_friendly=False,
                spice_level=3,
                allergens=["peanut"],
                price=200,
                prep_minutes=15,
                rating=4.5,
            )
        )
        await db.commit()

    app = create_app()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Budget removed results
        tok_veg = (await client.post("/api/eval/token", json={"diet": "veg", "city": "Bengaluru"})).json()["token"]
        h_veg = {"Authorization": f"Bearer {tok_veg}"}
        r_budget = (
            await client.get("/api/restaurants", params={"city": "Bengaluru", "max_total": 40}, headers=h_veg)
        ).json()
        assert r_budget["total_found"] == 0
        assert "budget" in (r_budget["empty_reason"] or "").lower()
        assert "budget" in (r_budget["suggestion"] or "").lower()

        # 2. ETA removed results
        r_eta = (
            await client.get("/api/restaurants", params={"city": "Bengaluru", "max_eta": 5}, headers=h_veg)
        ).json()
        assert r_eta["total_found"] == 0
        assert "minutes" in (r_eta["empty_reason"] or "").lower()
        assert "eta" in (r_eta["suggestion"] or "").lower()

        # 3. Diet removed results -> never suggest relaxing diet
        r_diet = (await client.get("/api/restaurants", params={"city": "Kochi"}, headers=h_veg)).json()
        assert r_diet["total_found"] == 0
        assert "diet" in (r_diet["empty_reason"] or "").lower()
        sugg_diet = (r_diet["suggestion"] or "").lower()
        assert "relax" not in sugg_diet and "disable" not in sugg_diet and "remove your diet" not in sugg_diet

        # 4. Allergen removed results -> never suggest relaxing allergens
        tok_peanut = (
            await client.post(
                "/api/eval/token",
                json={"diet": "nonveg", "allergens": ["peanut"], "city": "Kochi"},
            )
        ).json()["token"]
        r_alg = (
            await client.get(
                "/api/restaurants",
                params={"city": "Kochi"},
                headers={"Authorization": f"Bearer {tok_peanut}"},
            )
        ).json()
        assert r_alg["total_found"] == 0
        assert "allergen" in (r_alg["empty_reason"] or "").lower()
        sugg_alg = (r_alg["suggestion"] or "").lower()
        assert "relax" not in sugg_alg and "disable" not in sugg_alg and "remove your allergen" not in sugg_alg
