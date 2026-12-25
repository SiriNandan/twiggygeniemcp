from collections.abc import AsyncGenerator
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
import uuid

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from backend.app.config import get_settings


class Base(DeclarativeBase):
    pass


_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None
_STRIP_ASYNC_PG_PARAMS = {"pgbouncer", "connection_limit", "sslmode", "supa"}


def normalize_db_url(url: str) -> str:
    cleaned = (url or "").strip().strip('"').strip("'")
    if cleaned.startswith("postgres://"):
        cleaned = "postgresql+asyncpg://" + cleaned[len("postgres://") :]
    elif cleaned.startswith("postgresql://") and "+asyncpg" not in cleaned:
        cleaned = "postgresql+asyncpg://" + cleaned[len("postgresql://") :]

    if cleaned.startswith("postgresql+asyncpg://") and "?" in cleaned:
        parts = urlsplit(cleaned)
        kept = [
            (k, v)
            for k, v in parse_qsl(parts.query, keep_blank_values=True)
            if k.lower() not in _STRIP_ASYNC_PG_PARAMS
        ]
        cleaned = urlunsplit(
            (parts.scheme, parts.netloc, parts.path, urlencode(kept), parts.fragment)
        )
    return cleaned


def build_engine(database_url: str) -> AsyncEngine:
    url = normalize_db_url(database_url)
    kwargs: dict[str, Any] = {"future": True}
    if url.startswith("postgresql+asyncpg"):
        # Supabase Transaction Pooler (PgBouncer port 6543) compatibility & concurrency bounds
        kwargs.update(
            {
                "pool_size": 5,
                "max_overflow": 10,
                "pool_pre_ping": True,
                "pool_recycle": 300,
                "connect_args": {
                    "statement_cache_size": 0,
                    "prepared_statement_name_func": lambda: f"__asyncpg_{uuid.uuid4().hex}__",
                },
            }
        )
    elif url.startswith("sqlite+aiosqlite"):
        kwargs["connect_args"] = {"timeout": 30}
    return create_async_engine(url, **kwargs)


def get_engine() -> AsyncEngine:
    global _engine
    if _engine is None:
        _engine = build_engine(get_settings().database_url)
    return _engine


def set_engine_override(engine: AsyncEngine | None) -> None:
    global _engine, _session_factory
    _engine = engine
    _session_factory = (
        async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
        if engine is not None
        else None
    )


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            get_engine(), expire_on_commit=False, class_=AsyncSession
        )
    return _session_factory


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    factory = get_session_factory()
    async with factory() as session:
        yield session
