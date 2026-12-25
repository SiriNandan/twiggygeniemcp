from contextlib import AsyncExitStack
import json
from typing import Any

import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


class MCPToolBridge:
    """Connects Genie Agent to Twiggy's /mcp Streamable HTTP endpoint using user's Bearer JWT."""

    def __init__(self, asgi_app: Any, bearer_token: str) -> None:
        self.asgi_app = asgi_app
        self.bearer_token = bearer_token
        self._stack = AsyncExitStack()
        self._session: ClientSession | None = None

    async def __aenter__(self) -> "MCPToolBridge":
        http_client = await self._stack.enter_async_context(
            httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=self.asgi_app),
                base_url="http://internal",
                headers={"Authorization": f"Bearer {self.bearer_token}"},
                timeout=30.0,
            )
        )
        read_stream, write_stream = await self._stack.enter_async_context(
            streamable_http_client("http://internal/mcp", http_client=http_client)
        )
        self._session = await self._stack.enter_async_context(
            ClientSession(read_stream, write_stream)
        )
        await self._session.initialize()
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        await self._stack.aclose()

    async def list_tools(self) -> list[dict[str, Any]]:
        assert self._session is not None
        res = await self._session.list_tools()
        return [
            {
                "name": t.name,
                "description": t.description or "",
                "inputSchema": getattr(t, "input_schema", None) or getattr(t, "inputSchema", None),
            }
            for t in res.tools
        ]

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        assert self._session is not None
        res = await self._session.call_tool(name, arguments or {})
        structured = getattr(res, "structured_content", None) or getattr(
            res, "structuredContent", None
        )
        if structured and isinstance(structured, dict):
            return structured
        if res.content:
            first = res.content[0]
            text = getattr(first, "text", "")
            if text:
                try:
                    parsed = json.loads(text)
                    return parsed if isinstance(parsed, dict) else {"result": parsed}
                except json.JSONDecodeError:
                    return {"text": text}
        return {}
