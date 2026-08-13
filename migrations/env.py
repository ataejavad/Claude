"""Alembic environment.

Standard 21: every schema change goes through a migration, and manual production
schema edits are prohibited. The URL is read from settings rather than
`alembic.ini` so that no credential is ever committed (Golden Rule 5).
"""

from __future__ import annotations

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from gos.kernel.config import get_settings

# Importing the models registers them on `Base.metadata`, which is what
# autogenerate compares against. Each new module adds its import here.
#
# messaging has no ORM models to import since ADR-0009 — it owns no
# database of its own, Matrix does.
from gos.modules.identity.infrastructure import models as identity_models  # noqa: F401
from gos.platform.db import models  # noqa: F401
from gos.platform.db.base import Base, JsonB

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

config.set_main_option("sqlalchemy.url", get_settings().database.dsn)


def render_item(type_: str, obj: object, autogen_context: object) -> str | bool:
    """Render the platform's custom column types as their PostgreSQL originals.

    `JsonB` exists so the ORM can also run on SQLite in tests. Migrations only
    ever run against PostgreSQL, so a generated revision should say
    `postgresql.JSONB` rather than reference an application class — a migration
    must keep working even if the class it was generated from is later renamed
    or deleted.
    """
    if type_ == "type" and isinstance(obj, JsonB):
        autogen_context.imports.add("from sqlalchemy.dialects import postgresql")  # type: ignore[attr-defined]
        return "postgresql.JSONB(astext_type=sa.Text())"
    return False


def _configure(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        compare_server_default=True,
        render_item=render_item,
        # Keeps every migration inside one transaction on PostgreSQL, so a
        # failed migration leaves no half-applied schema behind.
        transaction_per_migration=True,
    )


def run_migrations_offline() -> None:
    """Emit SQL to stdout without connecting, for review or manual application."""
    context.configure(
        url=get_settings().database.dsn,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def _run(connection: Connection) -> None:
    _configure(connection)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    """Apply migrations against a live database."""
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(_run)

    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
