import httpx
import pytest

from backend.app.main import create_app


@pytest.mark.asyncio
async def test_eval_token_contract_exact(async_engine):
    app = create_app()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/api/eval/token",
            json={
                "diet": "veg",
                "allergens": ["peanuts"],
                "city": "Bengaluru",
                "budget": 500,
            },
        )
        assert resp.status_code == 200
        body = resp.json()
        assert list(body.keys()) == ["token"]
        token = body["token"]
        assert isinstance(token, str) and len(token) > 20

        me_resp = await client.get(
            "/api/auth/me", headers={"Authorization": f"Bearer {token}"}
        )
        assert me_resp.status_code == 200
        me = me_resp.json()
        assert me["diet"] == "veg"
        assert me["allergens"] == ["peanut"]
        assert me["city"] == "Bengaluru"
        assert me["budget"] == 500
        assert "Bengaluru" in me["delivery_address"]


@pytest.mark.asyncio
async def test_eval_token_rejects_invalid_diet(async_engine):
    app = create_app()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/api/eval/token", json={"diet": "keto"})
        assert resp.status_code == 422


@pytest.mark.asyncio
async def test_register_login_and_patch_profile(async_engine):
    app = create_app()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        reg = await client.post(
            "/api/auth/register",
            json={
                "email": "siri@example.com",
                "password": "StrongPassword123!",
                "name": "Siri",
                "diet": "jain",
                "allergens": ["tree nuts"],
                "city": "Hyderabad",
                "budget": 600,
            },
        )
        assert reg.status_code == 201
        reg_body = reg.json()
        assert "token" in reg_body
        assert "password_hash" not in reg_body["user"]
        assert reg_body["user"]["allergens"] == ["tree_nut"]

        login = await client.post(
            "/api/auth/login",
            json={"email": "siri@example.com", "password": "StrongPassword123!"},
        )
        assert login.status_code == 200
        token = login.json()["token"]

        patched = await client.patch(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "allergens": ["peanuts", "dairy"],
                "delivery_address": "12 Jubilee Hills, Hyderabad",
            },
        )
        assert patched.status_code == 200
        updated = patched.json()
        assert updated["allergens"] == ["dairy", "peanut"]
        assert updated["delivery_address"] == "12 Jubilee Hills, Hyderabad"


@pytest.mark.asyncio
async def test_missing_or_bad_token_returns_401(async_engine):
    app = create_app()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        r1 = await client.get("/api/auth/me")
        assert r1.status_code == 401
        r2 = await client.get(
            "/api/auth/me", headers={"Authorization": "Bearer invalid.jwt.token"}
        )
        assert r2.status_code == 401
