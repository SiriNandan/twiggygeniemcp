from contextlib import asynccontextmanager
from collections.abc import AsyncIterator
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import func, select

from backend.app.api.auth import router as auth_router
from backend.app.api.carts import router as carts_router
from backend.app.api.chat import router as chat_router
from backend.app.api.eval import router as eval_router
from backend.app.api.orders import router as orders_router
from backend.app.api.restaurants import router as restaurants_router
from backend.app.config import get_settings
from backend.app.db import Base, get_engine, get_session_factory
from backend.app.mcp_server.server import create_mcp_http_bundle
from backend.app.models import Restaurant
from backend.app.services.cart_service import CommerceError
from backend.seed.seed_db import seed_database


class _MCPPathDispatchMiddleware:
    """Route /mcp and /mcp/ directly to the authenticated Streamable HTTP MCP app without 307 redirects."""

    def __init__(self, app: Any, mcp_app: Any) -> None:
        self.app = app
        self.mcp_app = mcp_app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] == "http" and scope.get("path") in ("/mcp", "/mcp/"):
            mcp_scope = dict(scope)
            mcp_scope["path"] = "/mcp"
            await self.mcp_app(mcp_scope, receive, send)
            return
        await self.app(scope, receive, send)


def create_app() -> FastAPI:
    settings = get_settings()
    mcp_starlette, mcp_authed = create_mcp_http_bundle()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        engine = get_engine()
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with get_session_factory()() as session:
            count = await session.scalar(select(func.count()).select_from(Restaurant))
            if (count or 0) == 0 and settings.dataset_path.exists():
                await seed_database(session, settings.dataset_path)
        async with mcp_starlette.router.lifespan_context(mcp_starlette):
            yield

    app = FastAPI(
        title="Twiggy Genie Commerce & MCP Platform",
        version="1.0.0",
        lifespan=lifespan,
    )

    # Register _MCPPathDispatchMiddleware FIRST so CORSMiddleware (added after) wraps
    # BOTH /mcp and /api/* as the outermost ASGI middleware (required for Browser MCP Inspector).
    app.add_middleware(_MCPPathDispatchMiddleware, mcp_app=mcp_authed)

    origins = [
        o.strip().rstrip("/") for o in settings.cors_origins.split(",") if o.strip()
    ] or ["*"]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_origin_regex=(
            r"^http://(localhost|127\.0\.0\.1)(:\d+)?$" if origins != ["*"] else None
        ),
        allow_credentials=(origins != ["*"]),
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Mcp-Session-Id"],
    )

    @app.exception_handler(CommerceError)
    async def handle_commerce_error(
        _request: Request, exc: CommerceError
    ) -> JSONResponse:
        body = {"code": exc.code, "message": exc.message}
        return JSONResponse(
            status_code=exc.status_code,
            content={**body, "detail": body},
        )

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(auth_router)
    app.include_router(eval_router)
    app.include_router(restaurants_router)
    app.include_router(carts_router)
    app.include_router(orders_router)
    app.include_router(chat_router)
    return app


app = create_app()
