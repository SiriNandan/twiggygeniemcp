from collections.abc import AsyncGenerator
from pathlib import Path
import shutil
import sqlite3

import json
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from backend.app.config import PROJECT_ROOT
from backend.app.db import Base, build_engine, set_engine_override
import backend.app.models  # noqa: F401 - register all models on Base.metadata


@pytest.fixture(scope="session")
def dataset_dir() -> Path:
    return PROJECT_ROOT / "dataset"


@pytest.fixture(scope="session")
def seeded_template_db(tmp_path_factory: pytest.TempPathFactory, dataset_dir: Path) -> Path:
    """Create and seed a template SQLite DB once per test session for fast per-test copies."""
    import asyncio
    from backend.seed.seed_db import seed_database

    template_path = tmp_path_factory.mktemp("template") / "seeded_template.db"

    async def _init() -> None:
        engine = build_engine(f"sqlite+aiosqlite:///{template_path.as_posix()}")
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
        async with factory() as session:
            await seed_database(session, dataset_dir)
        await engine.dispose()

    asyncio.run(_init())
    return template_path


@pytest_asyncio.fixture
async def async_engine(tmp_path: Path) -> AsyncGenerator[AsyncEngine, None]:
    db_file = tmp_path / "test_twiggy.db"
    engine = build_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    set_engine_override(engine)
    try:
        yield engine
    finally:
        set_engine_override(None)
        await engine.dispose()


@pytest_asyncio.fixture
async def seeded_engine(
    tmp_path: Path, seeded_template_db: Path
) -> AsyncGenerator[AsyncEngine, None]:
    db_file = tmp_path / "test_seeded.db"
    shutil.copyfile(seeded_template_db, db_file)
    engine = build_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}")
    set_engine_override(engine)
    try:
        yield engine
    finally:
        set_engine_override(None)
        await engine.dispose()


@pytest_asyncio.fixture
async def async_session(async_engine: AsyncEngine) -> AsyncGenerator[AsyncSession, None]:
    factory = async_sessionmaker(async_engine, expire_on_commit=False, class_=AsyncSession)
    async with factory() as session:
        yield session
