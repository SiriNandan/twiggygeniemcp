from collections.abc import AsyncGenerator
import json
import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from backend.app.agent.graph import AgentTurnError, run_agent_turn_stream
from backend.app.agent.llm import scrub_provider_detail
from backend.app.api.deps import (
    enforce_chat_rate_limit,
    extract_bearer_token,
    get_current_user,
)
from backend.app.db import get_db, get_session_factory
from backend.app.models import ChatMessage, ChatSession, User
from backend.app.schemas.chat import ChatRequest, ChatResponse
from backend.app.services.order_service import ensure_utc

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post(
    "",
    response_model=ChatResponse,
    dependencies=[Depends(enforce_chat_rate_limit)],
)
async def chat_sync(
    payload: ChatRequest,
    request: Request,
    token: str = Depends(extract_bearer_token),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ChatResponse:
    llm_override = getattr(request.app.state, "llm_override", None)
    done_data: dict[str, Any] | None = None
    try:
        async for ev in run_agent_turn_stream(
            asgi_app=request.app,
            db=db,
            user=current_user,
            bearer_token=token,
            message=payload.message,
            session_id=payload.session_id,
            llm_override=llm_override,
        ):
            if ev["event"] == "done":
                done_data = ev["data"]
    except AgentTurnError as exc:
        logger.warning(
            "Chat turn error for user %s (%s): %s",
            current_user.id,
            exc.code,
            exc.detail,
        )
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc
    except Exception as exc:
        logger.error(
            "Unhandled chat error for user %s: %s",
            current_user.id,
            scrub_provider_detail(str(exc)),
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "AGENT_UNAVAILABLE",
                "message": "Genie hit a temporary snag—please try again in a moment.",
            },
        ) from exc

    if done_data is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"code": "AGENT_INCOMPLETE", "message": "Agent failed to complete turn."},
        )
    return ChatResponse(**done_data)


@router.post(
    "/stream",
    dependencies=[Depends(enforce_chat_rate_limit)],
)
async def chat_stream(
    payload: ChatRequest,
    request: Request,
    token: str = Depends(extract_bearer_token),
    current_user: User = Depends(get_current_user),
) -> EventSourceResponse:
    llm_override = getattr(request.app.state, "llm_override", None)
    user_id = current_user.id

    async def _gen() -> AsyncGenerator[dict[str, str], None]:
        async with get_session_factory()() as s:
            u = await s.get(User, user_id)
            if u is None:
                yield {
                    "event": "error",
                    "data": json.dumps({"code": "UNAUTHORIZED", "message": "User not found."}),
                }
                return
            try:
                async for ev in run_agent_turn_stream(
                    asgi_app=request.app,
                    db=s,
                    user=u,
                    bearer_token=token,
                    message=payload.message,
                    session_id=payload.session_id,
                    llm_override=llm_override,
                ):
                    yield {"event": ev["event"], "data": json.dumps(ev["data"])}
            except AgentTurnError as exc:
                logger.warning(
                    "Chat stream error for user %s (%s): %s",
                    user_id,
                    exc.code,
                    exc.detail,
                )
                yield {
                    "event": "error",
                    "data": json.dumps({"code": exc.code, "message": exc.message}),
                }
            except Exception as exc:
                logger.error(
                    "Unhandled chat stream error for user %s: %s",
                    user_id,
                    scrub_provider_detail(str(exc)),
                )
                yield {
                    "event": "error",
                    "data": json.dumps(
                        {
                            "code": "AGENT_UNAVAILABLE",
                            "message": "Genie hit a temporary snag—please try again in a moment.",
                        }
                    ),
                }

    return EventSourceResponse(_gen())


@router.get("/sessions")
async def list_sessions(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    sessions = list(
        (
            await db.scalars(
                select(ChatSession)
                .where(ChatSession.user_id == current_user.id)
                .order_by(ChatSession.updated_at.desc())
            )
        ).all()
    )
    return {
        "sessions": [
            {
                "id": s.id,
                "title": s.title,
                "updated_at": ensure_utc(s.updated_at).isoformat(),
            }
            for s in sessions
        ]
    }


@router.get("/sessions/{session_id}/messages")
async def get_session_messages(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    session = await db.scalar(
        select(ChatSession).where(
            ChatSession.id == session_id, ChatSession.user_id == current_user.id
        )
    )
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")

    msgs = list(
        (
            await db.scalars(
                select(ChatMessage)
                .where(ChatMessage.session_id == session.id)
                .order_by(ChatMessage.created_at.asc())
            )
        ).all()
    )
    return {
        "session_id": session.id,
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "tool_calls": m.tool_calls or [],
                "created_at": ensure_utc(m.created_at).isoformat(),
            }
            for m in msgs
        ],
    }
