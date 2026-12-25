import asyncio
import json
import time
from typing import Any

import httpx
import pytest

from backend.app.agent.graph import compact_tool_result_for_llm, is_clear_order_confirmation
from backend.app.agent.llm import (
    GROQ_CHAT_URL,
    OPENROUTER_CHAT_URL,
    FallbackChatModel,
    LLMRateLimitError,
    LLMResponse,
    OpenAICompatibleChatModel,
    build_chat_model,
    build_genai_client,
    compute_retry_wait,
    is_daily_quota_exhausted,
    parse_retry_delay_seconds,
)
from backend.app.config import Settings
from backend.app.main import create_app


class ScriptedFakeLLM:
    """Deterministic scripted LLM for testing the LangGraph agent + MCP bridge offline."""

    def __init__(self, steps: list[LLMResponse]) -> None:
        self._steps = list(steps)
        self.calls: list[dict[str, Any]] = []

    async def generate_step(
        self,
        system_prompt: str,
        contents: list[Any],
        tools: list[dict[str, Any]],
    ) -> LLMResponse:
        self.calls.append(
            {"system_prompt": system_prompt, "contents_len": len(contents), "tools": [t["name"] for t in tools]}
        )
        return self._steps.pop(0)


@pytest.mark.asyncio
async def test_turn_gate_blocks_same_turn_place_order(seeded_engine):
    fake_llm = ScriptedFakeLLM(
        [
            LLMResponse(
                text="",
                tool_calls=[{"name": "add_to_cart", "args": {"dish_id": "D0001", "quantity": 1}}],
                input_tokens=100,
                output_tokens=20,
            ),
            LLMResponse(
                text="",
                tool_calls=[{"name": "preview_order", "args": {}}],
                input_tokens=120,
                output_tokens=20,
            ),
            # Malicious / hallucinated immediate place_order in same user turn:
            LLMResponse(
                text="",
                tool_calls=[{"name": "place_order", "args": {"confirmation_id": "conf_should_block"}}],
                input_tokens=150,
                output_tokens=20,
            ),
            LLMResponse(
                text="Here is your preview for Mysore Masala Dosa. Would you like me to place the order?",
                tool_calls=[],
                input_tokens=180,
                output_tokens=30,
            ),
        ]
    )

    app = create_app()
    app.state.llm_override = fake_llm
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            tok = (await client.post("/api/eval/token", json={"diet": "veg", "city": "Bengaluru"})).json()["token"]
            headers = {"Authorization": f"Bearer {tok}"}

            res = await client.post(
                "/api/chat",
                json={"message": "Order 1 Mysore Masala Dosa from R001"},
                headers=headers,
            )
            assert res.status_code == 200
            body = res.json()
            place_traces = [t for t in body["tool_calls"] if t["name"] == "place_order"]
            assert len(place_traces) == 1
            assert place_traces[0]["result"]["error"] == "TURN_GATE_BLOCKED"

            # Verify zero orders were placed in DB!
            orders = (await client.get("/api/orders", headers=headers)).json()["orders"]
            assert orders == []


@pytest.mark.asyncio
async def test_multi_turn_preview_then_confirm_places_order_via_mcp(seeded_engine):
    # Turn 1: add_to_cart -> preview_order -> ask confirmation
    # Turn 2: user says "Yes, place it" -> place_order succeeds!
    captured_cid: dict[str, str] = {}

    class TwoTurnFakeLLM:
        def __init__(self) -> None:
            self.step = 0

        async def generate_step(self, system_prompt: str, contents: list[Any], tools: list[dict[str, Any]]) -> LLMResponse:
            self.step += 1
            if self.step == 1:
                return LLMResponse(
                    text="",
                    tool_calls=[
                        {"name": "search_restaurants", "args": {"city": "Bengaluru", "limit": 3}},
                        {"name": "add_to_cart", "args": {"dish_id": "D0001", "quantity": 1}},
                    ],
                    input_tokens=100,
                    output_tokens=25,
                )
            if self.step == 2:
                return LLMResponse(
                    text="",
                    tool_calls=[{"name": "preview_order", "args": {}}],
                    input_tokens=140,
                    output_tokens=15,
                )
            if self.step == 3:
                # Extract confirmation_id from last tool result in contents
                last = str(contents[-1])
                import re
                m = re.search(r"conf_[A-Za-z0-9_-]+", last)
                assert m is not None
                captured_cid["cid"] = m.group(0)
                return LLMResponse(
                    text=f"Preview ready (ID: {captured_cid['cid']}). Confirm order?",
                    tool_calls=[],
                    input_tokens=160,
                    output_tokens=20,
                )
            if self.step == 4:
                # System prompt on Turn 2 must include active cart dish_id context for follow-ups like 'make it two'
                assert "D0001" in system_prompt
                return LLMResponse(
                    text="",
                    tool_calls=[{"name": "place_order", "args": {"confirmation_id": captured_cid["cid"]}}],
                    input_tokens=180,
                    output_tokens=20,
                )
            return LLMResponse(
                text="Your order has been placed!",
                tool_calls=[],
                input_tokens=200,
                output_tokens=15,
            )

    app = create_app()
    app.state.llm_override = TwoTurnFakeLLM()
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            tok = (await client.post("/api/eval/token", json={"diet": "veg", "city": "Bengaluru"})).json()["token"]
            headers = {"Authorization": f"Bearer {tok}"}

            t1 = (
                await client.post(
                    "/api/chat",
                    json={"message": "Get me a Mysore Masala Dosa"},
                    headers=headers,
                )
            ).json()
            sid = t1["session_id"]
            assert "Confirm order?" in t1["reply"]

            # Turn 2 via SSE stream endpoint!
            sse_resp = await client.post(
                "/api/chat/stream",
                json={"message": "Yes, confirm and place the order", "session_id": sid},
                headers=headers,
            )
            assert sse_resp.status_code == 200
            raw_sse = sse_resp.text
            assert "event: tool_start" in raw_sse
            assert "event: order_update" in raw_sse
            assert "Your order has been placed!" in raw_sse

            orders = (await client.get("/api/orders", headers=headers)).json()["orders"]
            assert len(orders) == 1
            assert orders[0]["status"] == "PLACED"

            # Verify session messages persisted
            hist = (await client.get(f"/api/chat/sessions/{sid}/messages", headers=headers)).json()
            assert len(hist["messages"]) == 4  # 2 user + 2 assistant


def test_llm_client_dual_mode_switch():
    s_api = Settings(llm_provider="gemini_api", gemini_api_key="test-key-123")
    c_api = build_genai_client(s_api)
    assert c_api is not None

    s_vertex = Settings(
        llm_provider="vertex_ai",
        gcp_project_id="demo-gcp-proj",
        gcp_location="us-central1",
    )
    # Vertex without local ADC raises or initializes vertex config; verify branch selection
    try:
        c_vertex = build_genai_client(s_vertex)
        assert c_vertex._api_client.vertexai is True
    except Exception as exc:
        # In sandbox without gcloud ADC credentials, google-auth DefaultCredentialsError proves vertex branch ran
        assert "credentials" in str(exc).lower() or "project" in str(exc).lower()


def test_build_chat_model_groq_and_openrouter():
    s_groq = Settings(
        llm_provider="groq",
        groq_api_key="gsk_test_123",
        groq_model="llama-3.3-70b-versatile",
    )
    m_groq = build_chat_model(s_groq)
    assert isinstance(m_groq, OpenAICompatibleChatModel)
    assert m_groq.base_url == GROQ_CHAT_URL
    assert m_groq.api_key == "gsk_test_123"
    assert m_groq.model == "llama-3.3-70b-versatile"

    s_or = Settings(
        llm_provider="openrouter",
        openrouter_api_key="sk-or-test-456",
        openrouter_model="meta-llama/llama-3.3-70b-instruct",
    )
    m_or = build_chat_model(s_or)
    assert isinstance(m_or, OpenAICompatibleChatModel)
    assert m_or.base_url == OPENROUTER_CHAT_URL
    assert m_or.api_key == "sk-or-test-456"

    msgs = m_groq._build_messages(
        "sys",
        [
            {"role": "user", "content": "hi"},
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "call_1",
                        "type": "function",
                        "function": {"name": "search_restaurants", "arguments": "{}"},
                    }
                ],
            },
            {"role": "user", "tool_results": [{"name": "search_restaurants", "result": {"ok": True}}]},
        ],
    )
    assert msgs[0] == {"role": "system", "content": "sys"}
    assert msgs[2]["role"] == "assistant"
    assert msgs[3] == {
        "role": "tool",
        "tool_call_id": "call_1",
        "name": "search_restaurants",
        "content": '{"ok": true}',
    }


@pytest.mark.asyncio
async def test_retry_delay_ms_and_s_and_no_early_retry_on_long_wait_or_daily_quota(monkeypatch):
    assert parse_retry_delay_seconds(None, "Please try again in 975ms.") == pytest.approx(0.975)
    assert parse_retry_delay_seconds(None, '{"retryDelay": "4s"}') == pytest.approx(4.0)
    assert parse_retry_delay_seconds({"retry-after": "2.5"}, "") == pytest.approx(2.5)

    # Provider asks for >15s wait -> compute_retry_wait returns None (do NOT retry early)
    assert compute_retry_wait(explicit_delay=25.0, attempt=0, remaining_budget=60.0) is None
    assert is_daily_quota_exhausted("Rate limit reached on requests per day (RPD)") is True
    assert is_daily_quota_exhausted("Rate limit reached on tokens per minute (TPM)") is False

    # Mocked 429 with "975ms" retries once and succeeds
    calls = {"n": 0}

    async def fake_post(self, url, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(
                429,
                text='{"error":{"message":"TPM limit reached. Please try again in 975ms."}}',
            )
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "Recovered after 975ms!"}}],
                "usage": {"prompt_tokens": 50, "completion_tokens": 5},
            },
        )

    async def fast_sleep(_sec):
        return None

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    monkeypatch.setattr(asyncio, "sleep", fast_sleep)

    model = OpenAICompatibleChatModel(api_key="gsk_test", model="test-m", base_url=GROQ_CHAT_URL)
    resp = await model.generate_step("sys", [{"role": "user", "content": "hi"}], [])
    assert calls["n"] == 2
    assert resp.text == "Recovered after 975ms!"

    # Long wait (>15s) or daily quota -> must NOT retry
    for body in (
        '{"error":{"message":"Please try again in 42s."}}',
        '{"error":{"message":"Daily quota exceeded (requests per day)."}}',
    ):
        calls["n"] = 0

        async def fail_post(self, url, _body=body, **kwargs):
            calls["n"] += 1
            return httpx.Response(429, text=_body)

        monkeypatch.setattr(httpx.AsyncClient, "post", fail_post)
        with pytest.raises(LLMRateLimitError):
            await model.generate_step("sys", [{"role": "user", "content": "hi"}], [])
        assert calls["n"] == 1


@pytest.mark.asyncio
async def test_fallback_model_and_overall_turn_deadline(seeded_engine, monkeypatch):
    s_fb = Settings(
        llm_provider="gemini_api",
        gemini_api_key="AIzaTest",
        gemini_model="gemini-3.5-flash-lite",
        llm_fallback_provider="groq",
        groq_api_key="gsk_test",
        groq_model="llama-3.3-70b-versatile",
    )
    built = build_chat_model(s_fb)
    assert isinstance(built, FallbackChatModel)

    class FailingPrimary:
        async def generate_step(self, **kwargs):
            raise LLMRateLimitError(detail="429 primary exhausted")

    class WorkingFallback:
        async def generate_step(self, **kwargs):
            return LLMResponse(text="Handled by fallback!", tool_calls=[], input_tokens=10, output_tokens=4)

    fb_wrapper = FallbackChatModel(primary=FailingPrimary(), fallback=WorkingFallback())
    out = await fb_wrapper.generate_step("sys", [{"role": "user", "content": "hi"}], [], deadline=time.monotonic() + 30)
    assert out.text == "Handled by fallback!"

    # Overall turn deadline cuts off slow hung LLM
    class HungLLM:
        async def generate_step(self, system_prompt, contents, tools):
            await asyncio.sleep(10.0)
            return LLMResponse(text="never")

    from backend.app.config import get_settings

    monkeypatch.setattr(
        "backend.app.agent.graph.get_settings",
        lambda: get_settings().model_copy(update={"chat_turn_timeout_seconds": 5.0}),
    )
    # Force deadline expiry quickly via small timeout check
    from backend.app.agent.graph import _invoke_llm_step
    from backend.app.agent.llm import LLMProviderError

    with pytest.raises(LLMProviderError) as exc_info:
        await _invoke_llm_step(
            HungLLM(),
            system_prompt="sys",
            contents=[],
            tools=[],
            deadline=time.monotonic() + 0.35,
        )
    assert exc_info.value.code == "LLM_TIMEOUT"


@pytest.mark.asyncio
async def test_tool_payload_compaction_search_5_menu_up_to_20_and_full_ui_trace(seeded_engine):
    captured_llm_inputs: list[Any] = []

    class InspectingLLM:
        def __init__(self) -> None:
            self.step = 0

        async def generate_step(self, system_prompt: str, contents: list[Any], tools: list[dict[str, Any]]) -> LLMResponse:
            self.step += 1
            captured_llm_inputs.append(list(contents))
            if self.step == 1:
                return LLMResponse(
                    text="",
                    tool_calls=[
                        {"name": "search_restaurants", "args": {"city": "Bengaluru", "limit": 10}},
                        {"name": "get_menu", "args": {"restaurant_id": "R001"}},
                    ],
                )
            return LLMResponse(text="Found options for you!", tool_calls=[])

    app = create_app()
    app.state.llm_override = InspectingLLM()
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            tok = (await client.post("/api/eval/token", json={"diet": "nonveg", "city": "Bengaluru"})).json()["token"]
            headers = {"Authorization": f"Bearer {tok}"}

            res = (await client.post("/api/chat", json={"message": "Show options"}, headers=headers)).json()

            # UI trace keeps full 10 restaurants and all 25 R001 dishes
            ui_search = res["tool_calls"][0]["result"]["restaurants"]
            ui_menu = res["tool_calls"][1]["result"]["dishes"]
            assert len(ui_search) == 10
            assert len(ui_menu) == 25

            # LLM received at most 5 search results and up to 20 eligible menu dishes (> 5!)
            llm_tool_results = captured_llm_inputs[1][-1]["tool_results"]
            llm_search = llm_tool_results[0]["result"]["restaurants"]
            llm_menu = llm_tool_results[1]["result"]["dishes"]
            assert len(llm_search) == 5
            assert 5 < len(llm_menu) <= 20
            expected_dish_keys = {"id", "name", "price", "spice_level", "eta_minutes", "allergens"}
            assert set(llm_menu[0].keys()) == expected_dish_keys
            if llm_search[0]["matching_dishes_preview"]:
                assert set(llm_search[0]["matching_dishes_preview"][0].keys()) == expected_dish_keys


@pytest.mark.asyncio
async def test_provider_failure_hides_raw_error_keeps_cart_and_retry_vs_add_more_vs_make_it_two(seeded_engine):
    class MultiCaseCartLLM:
        def __init__(self) -> None:
            self.call_no = 0

        async def generate_step(self, system_prompt: str, contents: list[Any], tools: list[dict[str, Any]]) -> LLMResponse:
            self.call_no += 1
            if self.call_no == 1:
                # Turn 1 Step 1: adds 1x D0001 to cart
                return LLMResponse(
                    text="",
                    tool_calls=[{"name": "add_to_cart", "args": {"dish_id": "D0001", "quantity": 1}}],
                )
            if self.call_no == 2:
                # Turn 1 Step 2: provider rate-limit failure with sensitive raw detail
                raise LLMRateLimitError(detail="429 secret key=AIzaSECRET999 org_123456 quota hit")
            if self.call_no == 3:
                # Turn 2 (repeat of same failed prompt): LLM calls add_to_cart(quantity=1) without set_quantity
                return LLMResponse(
                    text="",
                    tool_calls=[{"name": "add_to_cart", "args": {"dish_id": "D0001", "quantity": 1}}],
                )
            if self.call_no == 4:
                return LLMResponse(text="Ready in your tiffin!", tool_calls=[])
            if self.call_no == 5:
                # Turn 3 ("add one more"): must increase quantity 1 -> 2
                return LLMResponse(
                    text="",
                    tool_calls=[{"name": "add_to_cart", "args": {"dish_id": "D0001", "quantity": 1}}],
                )
            if self.call_no == 6:
                return LLMResponse(text="Added one more!", tool_calls=[])
            if self.call_no == 7:
                # Turn 4 (non-failed repeat "add another"): increases 2 -> 3
                return LLMResponse(
                    text="",
                    tool_calls=[{"name": "add_to_cart", "args": {"dish_id": "D0001", "quantity": 1}}],
                )
            if self.call_no == 8:
                return LLMResponse(text="Now 3!", tool_calls=[])
            if self.call_no == 9:
                # Turn 5 ("make it two"): sets quantity 3 -> 2 even if LLM omitted set_quantity
                return LLMResponse(
                    text="",
                    tool_calls=[{"name": "add_to_cart", "args": {"dish_id": "D0001", "quantity": 2}}],
                )
            return LLMResponse(text="Set to two!", tool_calls=[])

    app = create_app()
    app.state.llm_override = MultiCaseCartLLM()
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            tok = (await client.post("/api/eval/token", json={"diet": "veg", "city": "Bengaluru"})).json()["token"]
            headers = {"Authorization": f"Bearer {tok}"}

            # Turn 1 via SSE stream: fails mid-turn after adding D0001
            sse = await client.post(
                "/api/chat/stream",
                json={"message": "Order 1 Mysore Masala Dosa"},
                headers=headers,
            )
            assert sse.status_code == 200
            assert "AIzaSECRET999" not in sse.text
            assert "org_123456" not in sse.text
            assert '"code": "LLM_RATE_LIMITED"' in sse.text
            assert "cart changes were kept" in sse.text.lower()

            cart_after_t1 = (await client.get("/api/cart", headers=headers)).json()
            assert cart_after_t1["items"][0]["quantity"] == 1

            # Turn 2: repeat of the exact same failed request -> stays at 1 (idempotent retry)
            t2 = (await client.post("/api/chat", json={"message": "Order 1 Mysore Masala Dosa"}, headers=headers)).json()
            sid = t2["session_id"]
            cart_after_retry = (await client.get("/api/cart", headers=headers)).json()
            assert cart_after_retry["items"][0]["quantity"] == 1

            # Turn 3: "add one more" -> increases quantity to 2
            await client.post("/api/chat", json={"message": "add one more", "session_id": sid}, headers=headers)
            cart_after_more = (await client.get("/api/cart", headers=headers)).json()
            assert cart_after_more["items"][0]["quantity"] == 2

            # Turn 4: increase to 3, then Turn 5 "make it two" -> sets quantity to 2 (not 3 + 2 = 5)
            await client.post("/api/chat", json={"message": "add another", "session_id": sid}, headers=headers)
            assert (await client.get("/api/cart", headers=headers)).json()["items"][0]["quantity"] == 3

            await client.post("/api/chat", json={"message": "make it two", "session_id": sid}, headers=headers)
            assert (await client.get("/api/cart", headers=headers)).json()["items"][0]["quantity"] == 2


def test_is_clear_order_confirmation_classifier():
    for ok in ("yes", "Yes, confirm!", "place it", "haan", "Ji haan", "go ahead", "order kar do"):
        assert is_clear_order_confirmation(ok) is True, f"Expected True for {ok!r}"

    for blocked in (
        "",
        "no",
        "wait",
        "not yet",
        "nahi",
        "yes?",
        "yes, can you place it?",
        "yes but remove the naan",
        "yes instead add one more",
        "haan par kam karo",
        "make it two",
        "remove the dosa",
    ):
        assert is_clear_order_confirmation(blocked) is False, f"Expected False for {blocked!r}"


@pytest.mark.asyncio
async def test_confirmation_gate_yes_no_edit_after_preview_and_expired_id(seeded_engine):
    from datetime import datetime, timedelta, timezone
    from sqlalchemy import update
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
    from backend.app.models import OrderConfirmation

    factory = async_sessionmaker(seeded_engine, expire_on_commit=False, class_=AsyncSession)

    class GateTestLLM:
        def __init__(self) -> None:
            self.mode = "preview"
            self.step = 0

        async def generate_step(
            self, system_prompt: str, contents: list[Any], tools: list[dict[str, Any]]
        ) -> LLMResponse:
            self.step += 1
            if self.mode == "preview":
                if self.step == 1:
                    return LLMResponse(
                        text="",
                        tool_calls=[
                            {"name": "add_to_cart", "args": {"dish_id": "D0001", "quantity": 1, "set_quantity": True}},
                            {"name": "preview_order", "args": {}},
                        ],
                    )
                return LLMResponse(text="Here is your bill preview. Place order?", tool_calls=[])

            if self.mode == "attempt_place":
                if self.step == 1:
                    # Deliberately pass a bogus confirmation_id to verify graph.py pins the preview's confirmation_id
                    return LLMResponse(
                        text="",
                        tool_calls=[{"name": "place_order", "args": {"confirmation_id": "conf_hallucinated"}}],
                    )
                return LLMResponse(text="Processed confirmation step.", tool_calls=[])

            return LLMResponse(text="Okay, holding off.", tool_calls=[])

    fake_llm = GateTestLLM()
    app = create_app()
    app.state.llm_override = fake_llm

    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            tok = (await client.post("/api/eval/token", json={"diet": "veg", "city": "Bengaluru"})).json()["token"]
            headers = {"Authorization": f"Bearer {tok}"}

            # 1) Preview -> "no" must block place_order, and a follow-up "yes" WITHOUT a fresh preview must ALSO block!
            fake_llm.mode, fake_llm.step = "preview", 0
            p1 = (await client.post("/api/chat", json={"message": "Order 1 Mysore Masala Dosa"}, headers=headers)).json()
            sid = p1["session_id"]

            fake_llm.mode, fake_llm.step = "attempt_place", 0
            r_no = (await client.post("/api/chat", json={"message": "no, wait", "session_id": sid}, headers=headers)).json()
            assert r_no["tool_calls"][0]["result"]["error"] == "TURN_GATE_BLOCKED"
            assert (await client.get("/api/orders", headers=headers)).json()["orders"] == []

            # Previous assistant turn was r_no (no preview shown on that turn) -> "yes" still blocked!
            fake_llm.mode, fake_llm.step = "attempt_place", 0
            r_stale_yes = (await client.post("/api/chat", json={"message": "yes", "session_id": sid}, headers=headers)).json()
            assert r_stale_yes["tool_calls"][0]["result"]["error"] == "TURN_GATE_BLOCKED"
            assert (await client.get("/api/orders", headers=headers)).json()["orders"] == []

            # 2) Preview -> "yes but remove the naan" (conditional change request) must block place_order
            fake_llm.mode, fake_llm.step = "preview", 0
            await client.post("/api/chat", json={"message": "Show preview again", "session_id": sid}, headers=headers)

            fake_llm.mode, fake_llm.step = "attempt_place", 0
            r_cond = (
                await client.post(
                    "/api/chat",
                    json={"message": "yes but remove the naan", "session_id": sid},
                    headers=headers,
                )
            ).json()
            assert r_cond["tool_calls"][0]["result"]["error"] == "TURN_GATE_BLOCKED"
            assert (await client.get("/api/orders", headers=headers)).json()["orders"] == []

            # 3) Preview -> external cart edit after preview -> "yes" reaches backend and fails with CONFIRMATION_INVALIDATED
            fake_llm.mode, fake_llm.step = "preview", 0
            await client.post("/api/chat", json={"message": "Preview my dosa", "session_id": sid}, headers=headers)
            await client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 2, "set_quantity": True}, headers=headers)

            fake_llm.mode, fake_llm.step = "attempt_place", 0
            r_edited = (await client.post("/api/chat", json={"message": "yes", "session_id": sid}, headers=headers)).json()
            assert r_edited["tool_calls"][0]["result"]["error"] == "CONFIRMATION_INVALIDATED"
            assert (await client.get("/api/orders", headers=headers)).json()["orders"] == []

            # 4) Preview -> expired confirmation_id -> "yes" fails with CONFIRMATION_EXPIRED
            fake_llm.mode, fake_llm.step = "preview", 0
            p_exp = (await client.post("/api/chat", json={"message": "Preview again", "session_id": sid}, headers=headers)).json()
            exp_cid = [t["result"]["confirmation_id"] for t in p_exp["tool_calls"] if t["name"] == "preview_order"][0]
            async with factory() as db:
                await db.execute(
                    update(OrderConfirmation)
                    .where(OrderConfirmation.id == exp_cid)
                    .values(expires_at=datetime.now(timezone.utc) - timedelta(minutes=5))
                )
                await db.commit()

            fake_llm.mode, fake_llm.step = "attempt_place", 0
            r_expired = (await client.post("/api/chat", json={"message": "yes", "session_id": sid}, headers=headers)).json()
            assert r_expired["tool_calls"][0]["result"]["error"] == "CONFIRMATION_EXPIRED"
            assert (await client.get("/api/orders", headers=headers)).json()["orders"] == []

            # 5) Fresh preview -> "haan" pins exact preview confirmation_id and places order!
            fake_llm.mode, fake_llm.step = "preview", 0
            p_ok = (await client.post("/api/chat", json={"message": "Preview fresh bill", "session_id": sid}, headers=headers)).json()
            valid_cid = [t["result"]["confirmation_id"] for t in p_ok["tool_calls"] if t["name"] == "preview_order"][0]

            fake_llm.mode, fake_llm.step = "attempt_place", 0
            r_ok = (await client.post("/api/chat", json={"message": "haan", "session_id": sid}, headers=headers)).json()
            assert r_ok["tool_calls"][0]["args"]["confirmation_id"] == valid_cid
            assert r_ok["tool_calls"][0]["result"]["status"] == "PLACED"
            orders = (await client.get("/api/orders", headers=headers)).json()["orders"]
            assert len(orders) == 1
            assert orders[0]["id"] == r_ok["tool_calls"][0]["result"]["id"]

