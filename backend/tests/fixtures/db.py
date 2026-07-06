import logging
from collections.abc import AsyncGenerator

import asyncpg
import pytest
from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.db import models  # noqa: F401 — registers all tables on Base.metadata
from app.db.base import Base

logger = logging.getLogger(__name__)

_engine = create_async_engine(
    settings.TEST_DATABASE_URL.unicode_string(),
    poolclass=NullPool,
    echo=False,
)

TestingSessionLocal = async_sessionmaker(
    bind=_engine, expire_on_commit=False, class_=AsyncSession
)


@pytest.fixture(scope="session", autouse=True)
async def create_schema():
    """
    Create all tables once at the start of the test session and drop
    them at the end. Never called again between individual tests.
    """
    async with _engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        logger.debug("Test schema created.")

    yield

    async with _engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        logger.debug("Test schema dropped")


@pytest.fixture(scope="function")
async def connection() -> AsyncGenerator[AsyncConnection]:
    """
    Opens a single connection and begins a transaction that wraps the
    entire test. Never committed - rolled back in teardown.

    The session fixture binds to this connection so that all DB operations
    in the test share one transaction boundary.
    """
    async with _engine.connect() as conn:
        await conn.begin()
        logger.debug("Test connection opened, transaction begun")
        yield conn
        await conn.rollback()
        logger.debug("Test transaction rolled back")


@pytest.fixture(scope="function")
async def session(connection: AsyncConnection) -> AsyncGenerator[AsyncSession]:
    """
    Provides an AsyncSession bound to the test connection.

    Uses begin_nested() (SAVEPOINT) so that service-layer code which calls
    session.flush() works correctly — flush writes to the savepoint without
    committing to the outer transaction.

    expire_on_commit=False prevents SQLAlchemy from expiring attributes after
    a flush, which would trigger lazy loads on a potentially closed connection
    in async contexts.
    """
    async with AsyncSession(
        bind=connection,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    ) as sess:
        logger.debug("Test session opened")
        yield sess
        logger.debug("Test session closed")


@pytest.fixture(scope="function")
async def asyncpg_conn() -> AsyncGenerator[asyncpg.Connection]:
    """
    Provides a raw ``asyncpg.Connection`` wrapped in a transaction that
    is always rolled back.  Used by loaders (``copy_dataframe()``) and
    any test that needs the native asyncpg API rather than SQLAlchemy.
    """
    dsn = str(settings.TEST_DATABASE_URL_SYNC.unicode_string())
    conn = await asyncpg.connect(dsn=dsn)
    tr = conn.transaction()
    await tr.start()
    try:
        yield conn
    finally:
        await tr.rollback()
        await conn.close()
        logger.debug("Test asyncpg_conn closed")
