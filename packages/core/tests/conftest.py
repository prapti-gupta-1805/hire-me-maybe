"""DB fixtures. These tests need a migrated Postgres (compose, or CI's service container)."""

from collections.abc import AsyncIterator

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from core.config import get_core_settings


@pytest.fixture
async def db() -> AsyncIterator[AsyncSession]:
    """A session whose work is rolled back after the test, so tests never leave data behind.

    The outer transaction is never committed. Code under test can still call commit():
    with create_savepoint, that only commits a savepoint inside the outer transaction.
    """
    engine = create_async_engine(get_core_settings().database_url)
    async with engine.connect() as conn:
        outer = await conn.begin()
        session = AsyncSession(bind=conn, join_transaction_mode="create_savepoint")
        try:
            yield session
        finally:
            await session.close()
            await outer.rollback()
    await engine.dispose()
