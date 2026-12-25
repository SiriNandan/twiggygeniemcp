import asyncio
from collections.abc import AsyncIterator
import inspect
import logging
import re
import time
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.agent.llm import (
    LLMProviderError,
    LLMResponse,
    build_chat_model,
    estimate_cost_usd,
    scrub_provider_detail,
)
from backend.app.agent.mcp_client import MCPToolBridge
from backend.app.agent.prompts import build_system_prompt
from backend.app.config import get_settings
from backend.app.db import get_session_factory
from backend.app.models import ChatMessage, ChatSession, User, utcnow
from backend.app.services.cart_service import view_cart_service

logger = logging.getLogger(__name__)

MAX_TOOL_ITERATIONS = 8
MAX_LLM_SEARCH_RESULTS = 5
MAX_LLM_MENU_DISHES = 20
CONF_REGEX = re.compile(r"conf_[A-Za-z0-9_-]+")
_SET_QTY_PHRASE_RE = re.compile(
    r"\b(?:make\s+it|set\s+(?:it|quantity|qty)\s+to|change\s+(?:it|quantity|qty)\s+to)\s+"
    r"(?:two|three|four|five|six|seven|eight|nine|ten|\d+)\b",
    re.IGNORECASE,
)
_CONFIRM_BLOCK_RE = re.compile(
    r"(?:"
    r"\?|"
    r"\b(?:no|nope|nah|nahi|naa|mat|dont|don't|do\s+not|never|"
    r"wait|hold|stop|pause|cancel|ruk|ruko|not\s+yet|later|"
    r"but|except|instead|however|although|par|lekin|magar|"
    r"remove|delete|drop|clear|swap|switch|change|replace|modify|edit|update|"
    r"add|more|less|fewer|extra|another|cheaper|different|other|"
    r"make\s+it|hata|hatao|badal|kam|zyada)\b"
    r")",
    re.IGNORECASE,
)
_CONFIRM_YES_RE = re.compile(
    r"\b(?:"
    r"yes|yep|yeah|yup|sure|ok|okay|confirm|confirmed|"
    r"place\s+it|place\s+order|place\s+the\s+order|order\s+it|"
    r"go\s+ahead|proceed|"
    r"haan|haa|ha|ji\s+haan|haanji|kar\s+do|kardo|order\s+kar\s+do|done"
    r")\b",
    re.IGNORECASE,
)


def _normalize_user_prompt(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def is_clear_order_confirmation(message: str) -> bool:
    """Return True only when the user gives an unambiguous affirmative without negations or edits."""
    cleaned = (message or "").strip()
    if not cleaned:
        return False
    if _CONFIRM_BLOCK_RE.search(cleaned):
        return False
    return bool(_CONFIRM_YES_RE.search(cleaned))


class AgentTurnError(RuntimeError):
    """Structured turn error carrying a client-safe code, message, and HTTP status."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        status_code: int = 503,
        cart_mutated: bool = False,
        detail: str = "",
    ) -> None:
        final_msg = (
            f"{message} Your cart changes were kept."
            if cart_mutated and "cart" not in message.lower()
            else message
        )
        super().__init__(final_msg)
        self.code = code
        self.message = final_msg
        self.status_code = status_code
        self.cart_mutated = cart_mutated
        self.detail = scrub_provider_detail(detail)


def compact_tool_result_for_llm(
    tool_name: str, result: dict[str, Any]
) -> dict[str, Any]:
    """Trim verbose catalog/menu tool outputs sent to the LLM while preserving UI traces."""
    if not isinstance(result, dict) or "error" in result:
        return result

    if tool_name == "search_restaurants" and "restaurants" in result:
        compact_rests = []
        for r in (result.get("restaurants") or [])[:MAX_LLM_SEARCH_RESULTS]:
            compact_dishes = [
                {
                    "id": d.get("id"),
                    "name": d.get("name"),
                    "price": d.get("price"),
                    "spice_level": d.get("spice_level"),
                    "eta_minutes": d.get("eta_minutes"),
                    "allergens": list(d.get("allergens") or []),
                }
                for d in (r.get("matching_dishes_preview") or [])[:3]
            ]
            compact_rests.append(
                {
                    "id": r.get("id"),
                    "name": r.get("name"),
                    "cuisine": r.get("cuisine"),
                    "eta_minutes": r.get("eta_minutes"),
                    "matching_dishes_preview": compact_dishes,
                }
            )
        out: dict[str, Any] = {
            "restaurants": compact_rests,
            "total_found": result.get("total_found", len(compact_rests)),
        }
        if result.get("empty_reason"):
            out["empty_reason"] = result["empty_reason"]
        if result.get("suggestion"):
            out["suggestion"] = result["suggestion"]
        return out

    if tool_name == "get_menu" and "dishes" in result:
        eligible_dishes = [
            d for d in (result.get("dishes") or []) if d.get("eligible", True)
        ][:MAX_LLM_MENU_DISHES]
        compact_menu_dishes = [
            {
                "id": d.get("id"),
                "name": d.get("name"),
                "price": d.get("price"),
                "spice_level": d.get("spice_level"),
                "eta_minutes": d.get("eta_minutes"),
                "allergens": list(d.get("allergens") or []),
            }
            for d in eligible_dishes
        ]
        rest = result.get("restaurant") or {}
        return {
            "restaurant": {
                "id": rest.get("id"),
                "name": rest.get("name"),
                "cuisine": rest.get("cuisine"),
                "eta_minutes": rest.get("eta_minutes"),
                "is_open": rest.get("is_open", True),
            },
            "dishes": compact_menu_dishes,
        }

    return result


async def _invoke_llm_step(
    llm: Any,
    *,
    system_prompt: str,
    contents: list[Any],
    tools: list[dict[str, Any]],
    deadline: float,
) -> LLMResponse:
    remaining = deadline - time.monotonic()
    if remaining <= 0.2:
        raise LLMProviderError(
            code="LLM_TIMEOUT",
            friendly_message="Genie took too long to respond—please try again in a moment.",
            detail="Turn deadline exceeded before LLM step",
        )
    sig = inspect.signature(llm.generate_step)
    kwargs: dict[str, Any] = {
        "system_prompt": system_prompt,
        "contents": contents,
        "tools": tools,
    }
    if "deadline" in sig.parameters:
        kwargs["deadline"] = deadline
    try:
        return await asyncio.wait_for(llm.generate_step(**kwargs), timeout=remaining)
    except asyncio.TimeoutError as exc:
        raise LLMProviderError(
            code="LLM_TIMEOUT",
            friendly_message="Genie took too long to respond—please try again in a moment.",
            detail=f"Turn exceeded overall {remaining:.1f}s budget",
        ) from exc


class AgentGraphState(TypedDict):
    contents: list[Any]
    pending_tool_calls: list[dict[str, Any]]
    tool_traces: list[dict[str, Any]]
    final_text: str
    iterations: int
    preview_called_this_turn: bool
    prior_session_had_preview: bool
    input_tokens: int
    output_tokens: int
    latest_order: dict[str, Any] | None


def _extract_session_preview_state(
    prior_messages: list[ChatMessage],
) -> tuple[bool, str | None, bool]:
    """Check whether the immediately preceding assistant turn presented an active order preview."""
    last_assistant: ChatMessage | None = None
    for msg in reversed(prior_messages):
        if msg.role == "assistant":
            last_assistant = msg
            break

    if last_assistant is None:
        return False, None, False

    # Track the latest unredeemed preview across the session so a high-value re-prompt
    # on the immediately preceding assistant turn still knows its confirmation_id.
    session_cid: str | None = None
    session_hv = False
    for msg in prior_messages:
        for tc in msg.tool_calls or []:
            tname = tc.get("name")
            res = tc.get("result") if isinstance(tc.get("result"), dict) else {}
            if tname == "preview_order" and res.get("confirmation_id") and "error" not in res:
                session_cid = str(res["confirmation_id"])
                session_hv = bool(res.get("requires_high_value_confirm", False))
            elif tname == "place_order" and res.get("id") and "error" not in res:
                session_cid = None
                session_hv = False
            elif tname == "add_to_cart" and "items" in res and "error" not in res:
                session_cid = None
                session_hv = False

    last_turn_cid: str | None = None
    last_turn_hv = False
    last_turn_reprompted_hv = False
    for tc in last_assistant.tool_calls or []:
        tname = tc.get("name")
        res = tc.get("result") if isinstance(tc.get("result"), dict) else {}
        if tname == "preview_order" and res.get("confirmation_id") and "error" not in res:
            last_turn_cid = str(res["confirmation_id"])
            last_turn_hv = bool(res.get("requires_high_value_confirm", False))
        elif tname in ("add_to_cart",) and "items" in res and "error" not in res:
            last_turn_cid = None
            last_turn_hv = False
        elif tname == "place_order":
            if res.get("id") and "error" not in res:
                last_turn_cid = None
                last_turn_hv = False
            elif res.get("error") == "HIGH_VALUE_CONFIRMATION_REQUIRED" and session_cid:
                last_turn_reprompted_hv = True

    if last_turn_cid:
        return True, last_turn_cid, last_turn_hv
    if last_turn_reprompted_hv and session_cid:
        return True, session_cid, True
    if last_assistant.content and not (last_assistant.tool_calls or []):
        matches = CONF_REGEX.findall(last_assistant.content)
        if matches:
            return True, matches[-1], session_hv
    return False, None, False


async def run_agent_turn_stream(
    *,
    asgi_app: Any,
    db: AsyncSession,
    user: User,
    bearer_token: str,
    message: str,
    session_id: str | None = None,
    llm_override: Any = None,
) -> AsyncIterator[dict[str, Any]]:
    """Execute one multi-step LangGraph agent turn over MCP and yield SSE-ready event dicts."""
    user_id = str(user.id)

    session: ChatSession | None = None
    if session_id:
        session = await db.scalar(
            select(ChatSession).where(
                ChatSession.id == session_id, ChatSession.user_id == user_id
            )
        )
    if session is None:
        session = ChatSession(
            user_id=user_id,
            title=message.strip()[:80] or "New Order Chat",
        )
        db.add(session)
        await db.commit()
        await db.refresh(session)

    sid = str(session.id)
    yield {"event": "session", "data": {"session_id": sid}}

    prior_messages = list(
        (
            await db.scalars(
                select(ChatMessage)
                .where(ChatMessage.session_id == sid)
                .order_by(ChatMessage.created_at.asc())
            )
        ).all()
    )

    # Detect whether this message is an exact repeat of an immediately preceding FAILED turn
    # (a turn where the user's message was saved, no assistant reply completed, and the user retried).
    prev_msg_for_user: ChatMessage | None = prior_messages[-1] if prior_messages else None
    if prev_msg_for_user is None:
        prev_msg_for_user = await db.scalar(
            select(ChatMessage)
            .join(ChatSession, ChatMessage.session_id == ChatSession.id)
            .where(ChatSession.user_id == user_id)
            .order_by(ChatMessage.created_at.desc())
            .limit(1)
        )
    is_failed_turn_retry = bool(
        prev_msg_for_user is not None
        and prev_msg_for_user.role == "user"
        and _normalize_user_prompt(prev_msg_for_user.content) == _normalize_user_prompt(message)
    )
    prior_had_preview, latest_cid, pending_hv = _extract_session_preview_state(prior_messages)
    initial_cart = await view_cart_service(db, user)
    system_prompt = build_system_prompt(
        user,
        latest_confirmation_id=latest_cid,
        current_cart=initial_cart,
        pending_high_value=pending_hv,
    )

    # Persist user message immediately
    user_msg = ChatMessage(session_id=sid, role="user", content=message)
    db.add(user_msg)
    await db.commit()

    history_contents: list[Any] = [
        {"role": m.role, "content": m.content}
        for m in prior_messages[-16:]
        if m.role in ("user", "assistant") and m.content
    ]
    history_contents.append({"role": "user", "content": message})

    settings = get_settings()
    turn_deadline = time.monotonic() + max(5.0, float(settings.chat_turn_timeout_seconds))
    llm = llm_override or build_chat_model(settings)

    retry_dedup_dish_ids: set[str] = {
        str(it["dish_id"]).strip().upper()
        for it in (initial_cart.get("items") or [])
        if int(it.get("quantity", 0)) > 0 and it.get("dish_id")
    }
    explicit_set_qty_intent = bool(_SET_QTY_PHRASE_RE.search(message or ""))
    user_confirmed_this_turn = is_clear_order_confirmation(message)
    cart_mutated_this_turn = False
    emitted_events: list[dict[str, Any]] = []

    try:
        async with MCPToolBridge(asgi_app, bearer_token) as mcp_bridge:
            mcp_tools = await mcp_bridge.list_tools()

            async def agent_node(state: AgentGraphState) -> dict[str, Any]:
                step_resp: LLMResponse = await _invoke_llm_step(
                    llm,
                    system_prompt=system_prompt,
                    contents=state["contents"],
                    tools=mcp_tools,
                    deadline=turn_deadline,
                )
                new_contents = list(state["contents"])
                if step_resp.tool_calls:
                    if step_resp.raw_content is not None:
                        new_contents.append(step_resp.raw_content)
                    else:
                        new_contents.append(
                            {
                                "role": "assistant",
                                "content": f"[Calling tools: {[c['name'] for c in step_resp.tool_calls]}]",
                            }
                        )
                return {
                    "contents": new_contents,
                    "pending_tool_calls": step_resp.tool_calls,
                    "final_text": step_resp.text if not step_resp.tool_calls else state["final_text"],
                    "iterations": state["iterations"] + 1,
                    "input_tokens": state["input_tokens"] + step_resp.input_tokens,
                    "output_tokens": state["output_tokens"] + step_resp.output_tokens,
                }

            async def tools_node(state: AgentGraphState) -> dict[str, Any]:
                nonlocal cart_mutated_this_turn
                tool_results_for_llm: list[dict[str, Any]] = []
                new_traces = list(state["tool_traces"])
                preview_called = state["preview_called_this_turn"]
                latest_order = state["latest_order"]

                for call in state["pending_tool_calls"]:
                    t_name = call["name"]
                    t_args = dict(call.get("args") or {})

                    # Only treat a repeat of the same failed request as an idempotent retry;
                    # also honor explicit "make it two" / "set quantity to N" phrasing.
                    if t_name == "add_to_cart":
                        did = str(t_args.get("dish_id") or "").strip().upper()
                        qty = int(t_args.get("quantity", 1) or 0)
                        if qty > 0 and not t_args.get("set_quantity"):
                            if is_failed_turn_retry and did in retry_dedup_dish_ids:
                                t_args["set_quantity"] = True
                                retry_dedup_dish_ids.discard(did)
                            elif explicit_set_qty_intent:
                                t_args["set_quantity"] = True

                    can_place_now = bool(
                        t_name == "place_order"
                        and not preview_called
                        and not cart_mutated_this_turn
                        and state["prior_session_had_preview"]
                        and latest_cid
                        and user_confirmed_this_turn
                    )
                    if can_place_now and latest_cid:
                        t_args["confirmation_id"] = latest_cid

                    emitted_events.append(
                        {"event": "tool_start", "data": {"name": t_name, "args": t_args}}
                    )

                    # Deterministic code-level Turn-Gate:
                    # Allow place_order ONLY when the previous assistant turn showed a preview
                    # AND the current user message is an unambiguous confirmation without edits.
                    if t_name == "place_order" and not can_place_now:
                        result = {
                            "error": "TURN_GATE_BLOCKED",
                            "message": (
                                "Cannot call place_order unless the previous assistant turn showed "
                                "an order preview and the user replied with a clear confirmation "
                                "(without negations or cart edits). Show a fresh preview and wait "
                                "for explicit confirmation."
                            ),
                        }
                    else:
                        result = await mcp_bridge.call_tool(t_name, t_args)

                    if t_name == "add_to_cart" and "items" in result and "error" not in result:
                        cart_mutated_this_turn = True

                    if t_name == "preview_order" and "confirmation_id" in result:
                        preview_called = True
                    if t_name == "place_order" and "id" in result and "error" not in result:
                        latest_order = result
                        emitted_events.append({"event": "order_update", "data": result})

                    trace_entry = {"name": t_name, "args": t_args, "result": result}
                    new_traces.append(trace_entry)
                    tool_results_for_llm.append(
                        {
                            "name": t_name,
                            "result": compact_tool_result_for_llm(t_name, result),
                        }
                    )
                    emitted_events.append({"event": "tool_end", "data": trace_entry})

                    if t_name in ("add_to_cart", "view_cart") and "items" in result:
                        emitted_events.append({"event": "cart_update", "data": result})
                    elif t_name == "place_order" and "id" in result and "error" not in result:
                        cart_snapshot = await mcp_bridge.call_tool("view_cart", {})
                        emitted_events.append({"event": "cart_update", "data": cart_snapshot})

                new_contents = list(state["contents"])
                new_contents.append({"role": "user", "tool_results": tool_results_for_llm})
                return {
                    "contents": new_contents,
                    "pending_tool_calls": [],
                    "tool_traces": new_traces,
                    "preview_called_this_turn": preview_called,
                    "latest_order": latest_order,
                }

            def should_continue(state: AgentGraphState) -> str:
                if state["pending_tool_calls"] and state["iterations"] < MAX_TOOL_ITERATIONS:
                    return "tools"
                return END

            workflow = StateGraph(AgentGraphState)
            workflow.add_node("agent", agent_node)
            workflow.add_node("tools", tools_node)
            workflow.set_entry_point("agent")
            workflow.add_conditional_edges("agent", should_continue, {"tools": "tools", END: END})
            workflow.add_edge("tools", "agent")
            compiled = workflow.compile()

            init_state: AgentGraphState = {
                "contents": history_contents,
                "pending_tool_calls": [],
                "tool_traces": [],
                "final_text": "",
                "iterations": 0,
                "preview_called_this_turn": False,
                "prior_session_had_preview": prior_had_preview,
                "input_tokens": 0,
                "output_tokens": 0,
                "latest_order": None,
            }

            final_state: AgentGraphState = init_state
            async for chunk in compiled.astream(init_state, stream_mode="values"):
                final_state = chunk
                while emitted_events:
                    yield emitted_events.pop(0)
    except Exception as exc:
        while emitted_events:
            yield emitted_events.pop(0)
        if isinstance(exc, AgentTurnError):
            raise
        if isinstance(exc, LLMProviderError):
            status_code = 429 if exc.code == "LLM_RATE_LIMITED" else 503
            raise AgentTurnError(
                exc.code,
                exc.friendly_message,
                status_code=status_code,
                cart_mutated=cart_mutated_this_turn,
                detail=exc.detail,
            ) from exc
        raise AgentTurnError(
            "AGENT_UNAVAILABLE",
            "Genie hit a temporary snag—please try again in a moment.",
            status_code=503,
            cart_mutated=cart_mutated_this_turn,
            detail=str(exc),
        ) from exc

    reply_text = final_state["final_text"].strip() or "I've updated your order details. Let me know how you'd like to proceed!"

    # Stream text chunks smoothly for SSE clients (G1)
    chunk_size = 48
    for idx in range(0, len(reply_text), chunk_size):
        yield {"event": "token", "data": {"delta": reply_text[idx : idx + chunk_size]}}

    async with get_session_factory()() as save_db:
        assistant_msg = ChatMessage(
            session_id=sid,
            role="assistant",
            content=reply_text,
            tool_calls=final_state["tool_traces"],
        )
        save_db.add(assistant_msg)
        sess_obj = await save_db.get(ChatSession, sid)
        if sess_obj is not None:
            sess_obj.updated_at = utcnow()
        await save_db.commit()

        refreshed_user = await save_db.get(User, user_id)
        cart_now = (
            await view_cart_service(save_db, refreshed_user)
            if refreshed_user is not None
            else {"items": [], "subtotal": 0, "estimated_total": 0}
        )

    usage = {
        "input_tokens": final_state["input_tokens"],
        "output_tokens": final_state["output_tokens"],
        "total_tokens": final_state["input_tokens"] + final_state["output_tokens"],
        "estimated_cost_usd": estimate_cost_usd(
            final_state["input_tokens"], final_state["output_tokens"]
        ),
        "tool_call_count": len(final_state["tool_traces"]),
    }

    yield {
        "event": "done",
        "data": {
            "session_id": sid,
            "reply": reply_text,
            "tool_calls": final_state["tool_traces"],
            "cart": cart_now,
            "latest_order": final_state["latest_order"],
            "usage": usage,
        },
    }
