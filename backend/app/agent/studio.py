"""LangGraph Studio entrypoint for visually inspecting and stepping through Twiggy Genie.

Run with:
    .\\.venv\\Scripts\\langgraph dev
"""

from typing import Annotated, Any, TypedDict

from langchain_core.messages import AIMessage, AnyMessage, BaseMessage, HumanMessage, ToolMessage
from langgraph.graph import END, StateGraph
from langgraph.graph.message import add_messages
from sqlalchemy import func, select

from backend.app.agent.llm import LLMResponse, build_chat_model
from backend.app.agent.prompts import build_system_prompt
from backend.app.config import get_settings
from backend.app.db import Base, get_engine, get_session_factory
from backend.app.models import Restaurant, User
from backend.app.services.auth_service import resolve_city_defaults
from backend.app.services.cart_service import (
    CommerceError,
    add_to_cart_service,
    view_cart_service,
)
from backend.app.services.catalog_service import (
    get_menu_service,
    search_restaurants_service,
)
from backend.app.services.order_service import (
    cancel_order_service,
    place_order_service,
    preview_order_service,
    track_order_service,
)
from backend.seed.seed_db import seed_database

MAX_TOOL_ITERATIONS = 8
STUDIO_USER_EMAIL = "studio-demo@twiggygenie.local"

STUDIO_TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "name": "search_restaurants",
        "description": "Search open restaurants matching the user's diet, allergens, cuisine, budget, spice level, and max delivery ETA.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "city": {"type": "string"},
                "cuisine": {"type": "string"},
                "max_price": {"type": "integer"},
                "min_rating": {"type": "number"},
                "max_eta": {"type": "integer"},
                "spice_level": {"type": "integer"},
                "query": {"type": "string"},
                "limit": {"type": "integer", "default": 10},
            },
        },
    },
    {
        "name": "get_menu",
        "description": "Retrieve a restaurant's menu filtered for the user's diet and allergens.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "restaurant_id": {"type": "string"},
                "max_price": {"type": "integer"},
                "spice_level": {"type": "integer"},
                "query": {"type": "string"},
            },
            "required": ["restaurant_id"],
        },
    },
    {
        "name": "add_to_cart",
        "description": "Add, update (set_quantity=true), or remove (quantity=0) a dish in the user's cart.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dish_id": {"type": "string"},
                "quantity": {"type": "integer", "default": 1},
                "replace_cart": {"type": "boolean", "default": False},
                "set_quantity": {"type": "boolean", "default": False},
            },
            "required": ["dish_id"],
        },
    },
    {
        "name": "view_cart",
        "description": "View the user's current cart, subtotal, fees, and ETA.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "preview_order",
        "description": "Preview itemized order total and generate a single-use confirmation_id.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "place_order",
        "description": "Place order with a valid confirmation_id AFTER explicit user confirmation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "confirmation_id": {"type": "string"},
                "high_value_confirmed": {"type": "boolean", "default": False},
            },
            "required": ["confirmation_id"],
        },
    },
    {
        "name": "track_order",
        "description": "Track order lifecycle status and remaining ETA.",
        "inputSchema": {
            "type": "object",
            "properties": {"order_id": {"type": "string"}},
            "required": ["order_id"],
        },
    },
    {
        "name": "cancel_order",
        "description": "Cancel an eligible order (PLACED or ACCEPTED).",
        "inputSchema": {
            "type": "object",
            "properties": {"order_id": {"type": "string"}},
            "required": ["order_id"],
        },
    },
]


class StudioState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    pending_tool_calls: list[dict[str, Any]]
    iterations: int
    preview_called_this_turn: bool
    prior_session_had_preview: bool
    latest_confirmation_id: str | None
    pending_high_value: bool


_db_ready = False


async def _ensure_db_and_studio_user() -> User:
    global _db_ready
    settings = get_settings()
    if not _db_ready:
        engine = get_engine()
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with get_session_factory()() as s:
            cnt = await s.scalar(select(func.count()).select_from(Restaurant))
            if (cnt or 0) == 0 and settings.dataset_path.exists():
                await seed_database(s, settings.dataset_path)
        _db_ready = True

    async with get_session_factory()() as s:
        user = await s.scalar(select(User).where(User.email == STUDIO_USER_EMAIL))
        if user is None:
            city, lat, lng, addr = resolve_city_defaults("Bengaluru")
            user = User(
                email=STUDIO_USER_EMAIL,
                name="LangGraph Studio Demo User",
                diet="veg",
                allergens=["peanut"],
                city=city,
                lat=lat,
                lng=lng,
                delivery_address=addr,
                budget=500,
                preferences={},
            )
            s.add(user)
            await s.commit()
            await s.refresh(user)
        return user


def _messages_to_contents(messages: list[BaseMessage]) -> list[dict[str, Any]]:
    contents: list[dict[str, Any]] = []
    for m in messages:
        if isinstance(m, HumanMessage):
            contents.append({"role": "user", "content": str(m.content)})
        elif isinstance(m, AIMessage) and m.content:
            contents.append({"role": "assistant", "content": str(m.content)})
        elif isinstance(m, ToolMessage):
            contents.append(
                {
                    "role": "user",
                    "tool_results": [{"name": m.name or "tool", "result": m.content}],
                }
            )
    return contents


async def agent_node(state: StudioState) -> dict[str, Any]:
    user = await _ensure_db_and_studio_user()
    async with get_session_factory()() as db:
        cart = await view_cart_service(db, user)

    # Detect fresh user turn (last message is HumanMessage) to reset per-turn counters
    msgs = state.get("messages") or []
    is_new_human_turn = bool(msgs and isinstance(msgs[-1], HumanMessage))
    iterations = 0 if is_new_human_turn else state.get("iterations", 0)
    preview_called_this_turn = False if is_new_human_turn else state.get("preview_called_this_turn", False)
    prior_had_preview = (
        state.get("prior_session_had_preview", False) or state.get("preview_called_this_turn", False)
        if is_new_human_turn
        else state.get("prior_session_had_preview", False)
    )

    system_prompt = build_system_prompt(
        user,
        latest_confirmation_id=state.get("latest_confirmation_id"),
        current_cart=cart,
        pending_high_value=state.get("pending_high_value", False),
    )

    llm = build_chat_model(get_settings())
    resp: LLMResponse = await llm.generate_step(
        system_prompt=system_prompt,
        contents=_messages_to_contents(msgs),
        tools=STUDIO_TOOL_SCHEMAS,
    )

    updates: dict[str, Any] = {
        "pending_tool_calls": resp.tool_calls,
        "iterations": iterations + 1,
        "preview_called_this_turn": preview_called_this_turn,
        "prior_session_had_preview": prior_had_preview,
    }
    if not resp.tool_calls:
        updates["messages"] = [AIMessage(content=resp.text or "Done!")]
    else:
        summary = ", ".join(f"{tc['name']}({tc.get('args', {})})" for tc in resp.tool_calls)
        updates["messages"] = [AIMessage(content=f"[Calling tools: {summary}]")]
    return updates


async def tools_node(state: StudioState) -> dict[str, Any]:
    user = await _ensure_db_and_studio_user()
    preview_called = state.get("preview_called_this_turn", False)
    latest_cid = state.get("latest_confirmation_id")
    pending_hv = state.get("pending_high_value", False)
    tool_messages: list[ToolMessage] = []

    async with get_session_factory()() as db:
        db_user = await db.get(User, user.id) or user
        for idx, call in enumerate(state.get("pending_tool_calls") or []):
            name = call["name"]
            args = dict(call.get("args") or {})
            try:
                if name == "place_order" and (
                    preview_called or not state.get("prior_session_had_preview", False)
                ):
                    result: dict[str, Any] = {
                        "error": "TURN_GATE_BLOCKED",
                        "message": "Show the preview to the user and wait for explicit confirmation first.",
                    }
                elif name == "search_restaurants":
                    result = await search_restaurants_service(db, db_user, **args)
                elif name == "get_menu":
                    result = await get_menu_service(db, db_user, **args)
                elif name == "add_to_cart":
                    result = await add_to_cart_service(db, db_user, **args)
                elif name == "view_cart":
                    result = await view_cart_service(db, db_user)
                elif name == "preview_order":
                    result = await preview_order_service(db, db_user)
                    if "confirmation_id" in result:
                        preview_called = True
                        latest_cid = result["confirmation_id"]
                        pending_hv = bool(result.get("requires_high_value_confirm", False))
                elif name == "place_order":
                    result = await place_order_service(db, db_user, **args)
                elif name == "track_order":
                    result = await track_order_service(db, db_user, **args)
                elif name == "cancel_order":
                    result = await cancel_order_service(db, db_user, **args)
                else:
                    result = {"error": "UNKNOWN_TOOL", "message": f"Unknown tool: {name}"}
            except (CommerceError, LookupError) as exc:
                code = getattr(exc, "code", "ERROR")
                result = {"error": code, "message": str(exc)}

            tool_messages.append(
                ToolMessage(content=str(result), name=name, tool_call_id=f"studio_{idx}_{name}")
            )

    return {
        "messages": tool_messages,
        "pending_tool_calls": [],
        "preview_called_this_turn": preview_called,
        "latest_confirmation_id": latest_cid,
        "pending_high_value": pending_hv,
    }


def should_continue(state: StudioState) -> str:
    if state.get("pending_tool_calls") and state.get("iterations", 0) < MAX_TOOL_ITERATIONS:
        return "tools"
    return END


_workflow = StateGraph(StudioState)
_workflow.add_node("agent", agent_node)
_workflow.add_node("tools", tools_node)
_workflow.set_entry_point("agent")
_workflow.add_conditional_edges("agent", should_continue, {"tools": "tools", END: END})
_workflow.add_edge("tools", "agent")

graph = _workflow.compile()
