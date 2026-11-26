"""Fixtures for tests that need the docker services (marker: needs_services).

They skip when the service is unreachable or, for Postgres, when the psycopg driver cannot load (the
Windows dev venv: Smart App Control blocks libpq). Run them in the api container:
    .\\tasks.ps1 test-services        (or: make test-services)
CI runs them against postgis/redis service containers.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, AsyncSession

from app.core.config import get_settings
from app.data import db


def _psycopg_error() -> str | None:
    try:
        import psycopg  # noqa: F401
    except ImportError as exc:
        return str(exc)
    return None


@pytest.fixture
async def engine() -> AsyncIterator[AsyncEngine]:
    reason = _psycopg_error()
    if reason:
        pytest.skip(f"psycopg cannot load here ({reason}); run .\\tasks.ps1 test-services")
    eng = db.create_engine(get_settings().DATABASE_URL, connect_args={"connect_timeout": 2})
    try:
        async with eng.connect() as conn:
            await asyncio.wait_for(conn.execute(text("SELECT 1")), timeout=3)
    except Exception as exc:
        await eng.dispose()
        pytest.skip(f"Postgres not reachable at DATABASE_URL: {exc!r}")
    yield eng
    await eng.dispose()
    await db.dispose_engine()  # the app's global engine, if a test used it


@pytest.fixture
async def conn(engine: AsyncEngine) -> AsyncIterator[AsyncConnection]:
    async with engine.connect() as connection:
        yield connection


@pytest.fixture
async def session(engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    """Session inside a transaction that is rolled back: tests leave no rows behind."""
    async with engine.connect() as connection:
        trans = await connection.begin()
        s = AsyncSession(bind=connection, expire_on_commit=False)
        try:
            yield s
        finally:
            await s.close()
            await trans.rollback()
