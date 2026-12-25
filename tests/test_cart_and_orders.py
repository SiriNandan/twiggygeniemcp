import asyncio
from datetime import datetime, timedelta, timezone
import json

import httpx
import pytest
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.app.main import create_app
from backend.app.models import Order, OrderConfirmation


@pytest.mark.asyncio
async def test_add_to_cart_guardrails_block_allergen_diet_and_closed(seeded_engine, dataset_dir):
    restaurants = json.loads((dataset_dir / "restaurants.json").read_text(encoding="utf-8"))
    dishes = json.loads((dataset_dir / "dishes.json").read_text(encoding="utf-8"))
    closed_rid = next(r["id"] for r in restaurants if not r["is_open"])
    closed_dish_id = next(d["id"] for d in dishes if d["restaurant_id"] == closed_rid and d["veg_type"] == "veg")

    app = create_app()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        tok = (
            await client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": ["tree nuts"], "city": "Bengaluru"},
            )
        ).json()["token"]
        headers = {"Authorization": f"Bearer {tok}"}

        # Non-veg dish D0002 blocked by veg diet
        r_diet = await client.post("/api/cart/items", json={"dish_id": "D0002", "quantity": 1}, headers=headers)
        assert r_diet.status_code == 400
        assert r_diet.json()["detail"]["code"] == "DIET_VIOLATION"

        # Tree-nut dish D0003 blocked by allergen
        r_all = await client.post("/api/cart/items", json={"dish_id": "D0003", "quantity": 1}, headers=headers)
        assert r_all.status_code == 400
        assert r_all.json()["detail"]["code"] == "ALLERGEN_CONFLICT"

        # Closed restaurant dish blocked
        r_closed = await client.post("/api/cart/items", json={"dish_id": closed_dish_id, "quantity": 1}, headers=headers)
        assert r_closed.status_code == 400
        assert r_closed.json()["detail"]["code"] == "RESTAURANT_CLOSED"


@pytest.mark.asyncio
async def test_cart_restaurant_switch_and_quantity_semantics(seeded_engine, dataset_dir):
    dishes = json.loads((dataset_dir / "dishes.json").read_text(encoding="utf-8"))
    r2_veg_dish = next(d["id"] for d in dishes if d["restaurant_id"] == "R002" and d["veg_type"] == "veg" and not d["allergens"])

    app = create_app()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        tok = (await client.post("/api/eval/token", json={"diet": "veg", "city": "Bengaluru"})).json()["token"]
        headers = {"Authorization": f"Bearer {tok}"}

        c1 = await client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=headers)
        assert c1.status_code == 200 and c1.json()["items"][0]["quantity"] == 1

        c2 = await client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=headers)
        assert c2.status_code == 200 and c2.json()["items"][0]["quantity"] == 2

        c3 = await client.post(
            "/api/cart/items",
            json={"dish_id": "D0001", "quantity": 4, "set_quantity": True},
            headers=headers,
        )
        assert c3.status_code == 200 and c3.json()["items"][0]["quantity"] == 4

        # Different restaurant without replace_cart fails cleanly
        diff = await client.post("/api/cart/items", json={"dish_id": r2_veg_dish, "quantity": 1}, headers=headers)
        assert diff.status_code == 409
        assert diff.json()["detail"]["code"] == "DIFFERENT_RESTAURANT_IN_CART"

        # With replace_cart=True replaces cart cleanly
        rep = await client.post(
            "/api/cart/items",
            json={"dish_id": r2_veg_dish, "quantity": 2, "replace_cart": True},
            headers=headers,
        )
        assert rep.status_code == 200
        assert rep.json()["restaurant"]["id"] == "R002"
        assert len(rep.json()["items"]) == 1 and rep.json()["items"][0]["dish_id"] == r2_veg_dish

        # quantity=0 removes item
        rem = await client.post(
            "/api/cart/items",
            json={"dish_id": r2_veg_dish, "quantity": 0},
            headers=headers,
        )
        assert rem.status_code == 200
        assert rem.json()["items"] == []


@pytest.mark.asyncio
async def test_confirmation_invalidated_on_cart_mutation_and_expiry(seeded_engine):
    app = create_app()
    transport = httpx.ASGITransport(app=app)
    factory = async_sessionmaker(seeded_engine, expire_on_commit=False, class_=AsyncSession)

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        tok = (await client.post("/api/eval/token", json={"diet": "veg", "city": "Bengaluru"})).json()["token"]
        headers = {"Authorization": f"Bearer {tok}"}

        await client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=headers)
        prev1 = (await client.post("/api/orders/preview", headers=headers)).json()
        cid1 = prev1["confirmation_id"]

        # Mutate cart -> cid1 must be invalidated
        await client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=headers)
        bad_mut = await client.post("/api/orders", json={"confirmation_id": cid1}, headers=headers)
        assert bad_mut.status_code == 409
        assert bad_mut.json()["detail"]["code"] == "CONFIRMATION_INVALIDATED"

        # New preview -> expire it in DB -> must reject with CONFIRMATION_EXPIRED
        prev2 = (await client.post("/api/orders/preview", headers=headers)).json()
        cid2 = prev2["confirmation_id"]
        async with factory() as db:
            await db.execute(
                update(OrderConfirmation)
                .where(OrderConfirmation.id == cid2)
                .values(expires_at=datetime.now(timezone.utc) - timedelta(minutes=5))
            )
            await db.commit()

        bad_exp = await client.post("/api/orders", json={"confirmation_id": cid2}, headers=headers)
        assert bad_exp.status_code == 409
        assert bad_exp.json()["detail"]["code"] == "CONFIRMATION_EXPIRED"


@pytest.mark.asyncio
async def test_concurrent_double_place_order_atomic(seeded_engine):
    app = create_app()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        tok = (await client.post("/api/eval/token", json={"diet": "veg", "city": "Bengaluru"})).json()["token"]
        headers = {"Authorization": f"Bearer {tok}"}

        await client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=headers)
        cid = (await client.post("/api/orders/preview", headers=headers)).json()["confirmation_id"]

        r1, r2 = await asyncio.gather(
            client.post("/api/orders", json={"confirmation_id": cid}, headers=headers),
            client.post("/api/orders", json={"confirmation_id": cid}, headers=headers),
        )
        statuses = sorted([r1.status_code, r2.status_code])
        assert statuses == [201, 409]
        loser = r1 if r1.status_code == 409 else r2
        assert loser.json()["detail"]["code"] == "CONFIRMATION_ALREADY_USED"

        orders = (await client.get("/api/orders", headers=headers)).json()["orders"]
        assert len(orders) == 1


@pytest.mark.asyncio
async def test_concurrent_first_cart_creation_and_requirements_pins(seeded_engine):
    from backend.app.config import PROJECT_ROOT

    reqs = (PROJECT_ROOT / "backend" / "requirements.txt").read_text(encoding="utf-8")
    assert "mcp>=2.4.0" in reqs
    assert "httpx2" in reqs

    app = create_app()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        tok = (await client.post("/api/eval/token", json={"diet": "veg", "city": "Bengaluru"})).json()["token"]
        headers = {"Authorization": f"Bearer {tok}"}

        c1, c2 = await asyncio.gather(
            client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=headers),
            client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=headers),
        )
        assert c1.status_code == 200 and c2.status_code == 200


@pytest.mark.asyncio
async def test_high_value_over_2000_and_soft_budget(seeded_engine):
    app = create_app()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        tok = (
            await client.post(
                "/api/eval/token",
                json={"diet": "veg", "city": "Bengaluru", "budget": 400},
            )
        ).json()["token"]
        headers = {"Authorization": f"Bearer {tok}"}

        # 7 * 343 = 2401 (> 2000 and > 400 budget)
        await client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 7}, headers=headers)
        preview = (await client.post("/api/orders/preview", headers=headers)).json()
        assert preview["total_amount"] > 2000
        assert preview["requires_high_value_confirm"] is True
        assert preview["budget_limit"] == 400
        assert preview["budget_exceeded"] is True

        cid = preview["confirmation_id"]
        # Without high_value_confirmed=True -> blocked, confirmation preserved
        blocked = await client.post(
            "/api/orders",
            json={"confirmation_id": cid, "high_value_confirmed": False},
            headers=headers,
        )
        assert blocked.status_code == 409
        assert blocked.json()["detail"]["code"] == "HIGH_VALUE_CONFIRMATION_REQUIRED"

        # With high_value_confirmed=True -> succeeds using DB user delivery_address
        placed = await client.post(
            "/api/orders",
            json={"confirmation_id": cid, "high_value_confirmed": True},
            headers=headers,
        )
        assert placed.status_code == 201
        order = placed.json()
        assert order["delivery_address"] == "Central Bengaluru, India"
        assert order["status"] == "PLACED"

        # Preference memory updated on user
        me = (await client.get("/api/auth/me", headers=headers)).json()
        assert "R001" in me["preferences"].get("favorite_restaurants", [])


@pytest.mark.asyncio
async def test_cross_user_isolation_and_order_simulator_and_cancel(seeded_engine):
    app = create_app()
    transport = httpx.ASGITransport(app=app)
    factory = async_sessionmaker(seeded_engine, expire_on_commit=False, class_=AsyncSession)

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        tok_a = (await client.post("/api/eval/token", json={"diet": "veg", "city": "Bengaluru"})).json()["token"]
        tok_b = (await client.post("/api/eval/token", json={"diet": "nonveg", "city": "Bengaluru"})).json()["token"]
        ha = {"Authorization": f"Bearer {tok_a}"}
        hb = {"Authorization": f"Bearer {tok_b}"}

        await client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=ha)
        # User B cart is completely isolated
        cart_b = (await client.get("/api/cart", headers=hb)).json()
        assert cart_b["items"] == []

        cid = (await client.post("/api/orders/preview", headers=ha)).json()["confirmation_id"]
        order_a = (await client.post("/api/orders", json={"confirmation_id": cid}, headers=ha)).json()
        oid = order_a["id"]

        # User B cannot access or cancel User A's order
        assert (await client.get(f"/api/orders/{oid}", headers=hb)).status_code == 404
        assert (await client.post(f"/api/orders/{oid}/cancel", headers=hb)).status_code == 404

        # Simulate elapsed time -> status advances to OUT_FOR_DELIVERY
        async with factory() as db:
            await db.execute(
                update(Order)
                .where(Order.id == oid)
                .values(created_at=datetime.now(timezone.utc) - timedelta(seconds=48))
            )
            await db.commit()

        tracked = (await client.get(f"/api/orders/{oid}", headers=ha)).json()
        assert tracked["status"] == "OUT_FOR_DELIVERY"

        # Cannot cancel once OUT_FOR_DELIVERY
        late_cancel = await client.post(f"/api/orders/{oid}/cancel", headers=ha)
        assert late_cancel.status_code == 409
        assert late_cancel.json()["detail"]["code"] == "ORDER_NOT_CANCELLABLE"

        # Fresh PLACED order can be cancelled
        await client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=ha)
        cid2 = (await client.post("/api/orders/preview", headers=ha)).json()["confirmation_id"]
        oid2 = (await client.post("/api/orders", json={"confirmation_id": cid2}, headers=ha)).json()["id"]
        cancelled = await client.post(f"/api/orders/{oid2}/cancel", headers=ha)
        assert cancelled.status_code == 200
        assert cancelled.json()["status"] == "CANCELLED"
