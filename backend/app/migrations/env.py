from logging.config import fileConfig

import uvloop
from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from app.core.config import settings
from app.db import models  # pyright: ignore[reportUnusedImport]  # noqa: F401
from app.db.base import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """
    Run migrations without an active database connection.

    Emits raw SQL to stdout or a file instead of executing against a live DB.
    Useful for generating migration scripts to hand off to a DBA or for
    environments where direct DB access is restricted.

    URL is derived from application settings — not read from alembic.ini —
    so offline output always reflects the same target as online mode.
    """
    context.configure(
        url=settings.DATABASE_URL.unicode_string(),
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    """
    Execute migrations synchronously within an active connection.

    Called via connection.run_sync() from run_migrations_online — Alembic's
    migration runner is synchronous, so it must be wrapped inside run_sync
    to work correctly with an AsyncEngine.
    """
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    """
    Run migrations against a live database connection (normal mode).

    Uses NullPool deliberately — Alembic migration runs are short-lived
    CLI processes, not long-running servers. A connection pool would be
    created and immediately discarded, so NullPool avoids that overhead
    and ensures connections are closed cleanly when the process exits.
    """
    configuration = config.get_section(config.config_ini_section)

    if configuration is None:
        raise RuntimeError(
            "Could not read the alembic config section from alembic.ini. "
            + "Ensure [alembic] section exists and the config file path is correct."
        )

    configuration["sqlalchemy.url"] = settings.DATABASE_URL.unicode_string()

    connectable = async_engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    uvloop.run(run_migrations_online())
