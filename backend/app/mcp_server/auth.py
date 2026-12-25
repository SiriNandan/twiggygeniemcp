from contextvars import ContextVar
import json
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.db import get_session_factory
from backend.app.models import User
from backend.app.services.auth_service import decode_access_token

current_mcp_user_id: ContextVar[str | None] = ContextVar(
    "current_mcp_user_id", default=None
)


async def _send_json_error(
    send: Any, status_code: int, code: str, message: str
) -> None:
    body = json.dumps({"error": code, "message": message}).encode("utf-8")
    headers = [
        (b"content-type", b"application/json"),
        (b"content-length", str(len(body)).encode("ascii")),
        (b"access-control-allow-origin", b"*"),
    ]
    if status_code == 401:
        headers.append((b"www-authenticate", b"Bearer"))
    await send({"type": "http.response.start", "status": status_code, "headers": headers})
    await send({"type": "http.response.body", "body": body})


class MCPBearerAuthMiddleware:
    """ASGI middleware enforcing per-request JWT bearer authentication on /mcp."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method = (scope.get("method") or "POST").upper()
        if method == "OPTIONS":
            await send(
                {
                    "type": "http.response.start",
                    "status": 204,
                    "headers": [
                        (b"access-control-allow-origin", b"*"),
                        (b"access-control-allow-methods", b"GET, POST, DELETE, OPTIONS"),
                        (
                            b"access-control-allow-headers",
                            b"Authorization, Content-Type, Accept, Mcp-Session-Id, MCP-Protocol-Version",
                        ),
                    ],
                }
            )
            await send({"type": "http.response.body", "body": b""})
            return

        raw_auth: str | None = None
        for k, v in scope.get("headers", []):
            if k.lower() == b"authorization":
                raw_auth = v.decode("latin-1")
                break

        if not raw_auth or not raw_auth.lower().startswith("bearer "):
            await _send_json_error(
                send, 401, "UNAUTHORIZED", "Missing Authorization: Bearer <token> header."
            )
            return

        token = raw_auth[7:].strip()
        try:
            user_id = decode_access_token(token)
        except ValueError as exc:
            await _send_json_error(send, 401, "UNAUTHORIZED", str(exc))
            return

        async with get_session_factory()() as db:
            user = await db.get(User, user_id)
            if user is None:
                await _send_json_error(send, 401, "UNAUTHORIZED", "User not found.")
                return

        ctx_token = current_mcp_user_id.set(user_id)
        try:
            await self.app(scope, receive, send)
        finally:
            current_mcp_user_id.reset(ctx_token)


async def get_authenticated_mcp_user(db: AsyncSession) -> User:
    uid = current_mcp_user_id.get()
    if not uid:
        raise PermissionError("Unauthenticated MCP tool invocation")
    user = await db.get(User, uid)
    if user is None:
        raise PermissionError("Authenticated MCP user no longer exists")
    return user
