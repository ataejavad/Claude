"""Migrations must produce exactly the schema the models describe.

This is the one thing that cannot be checked without a real PostgreSQL server,
and it is the failure that hurts most: the ORM and the database silently
disagreeing until a query fails in production. Skipped when no server is
configured; run in CI, where one is.

    GOS_TEST_DATABASE_URL=postgresql+asyncpg://gos:gos@localhost:5432/gos pytest
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable

import pytest
from alembic.autogenerate import compare_metadata
from alembic.command import downgrade, upgrade
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from gos.platform.db.base import Base
from tests.conftest import postgres_url

pytestmark = pytest.mark.requires_db

DATABASE_URL = postgres_url()

skip_without_database = pytest.mark.skipif(
    DATABASE_URL is None,
    reason="set GOS_TEST_DATABASE_URL to run the migration tests",
)


def alembic_config(url: str) -> Config:
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", url)
    return config


async def run_alembic(command: Callable[[Config, str], None], url: str, target: str) -> None:
    """Drive an Alembic command from an async test.

    `migrations/env.py` opens its own event loop with `asyncio.run`, which is
    right for the CLI and impossible from inside a running loop. Handing the
    command to a worker thread gives it the fresh thread it expects, without
    bending the production entry point to suit the tests.
    """
    await asyncio.to_thread(command, alembic_config(url), target)


@pytest.fixture
async def migrated_database(monkeypatch: pytest.MonkeyPatch) -> str:
    """A database at `head`, rebuilt from scratch for this test."""
    assert DATABASE_URL is not None
    monkeypatch.setenv("GOS_DATABASE__URL", DATABASE_URL)

    sync_url = DATABASE_URL.replace("+asyncpg", "")
    await run_alembic(downgrade, sync_url, "base")
    await run_alembic(upgrade, sync_url, "head")
    return DATABASE_URL


@skip_without_database
async def test_migrations_produce_the_models_schema(migrated_database: str) -> None:
    """`alembic upgrade head` must leave nothing for autogenerate to detect."""
    engine = create_async_engine(migrated_database)
    try:
        async with engine.connect() as connection:
            differences = await connection.run_sync(
                lambda sync_connection: compare_metadata(
                    MigrationContext.configure(sync_connection, opts={"compare_type": True}),
                    Base.metadata,
                )
            )
    finally:
        await engine.dispose()

    assert differences == [], (
        "The models and the migrations have drifted. Run "
        "`make revision m='...'` and commit the generated migration."
    )


@skip_without_database
async def test_every_migration_can_be_reversed(migrated_database: str) -> None:
    """A migration nobody can roll back is a migration nobody dares deploy."""
    sync_url = migrated_database.replace("+asyncpg", "")
    await run_alembic(downgrade, sync_url, "base")

    engine = create_async_engine(migrated_database)
    try:
        async with engine.connect() as connection:
            result = await connection.execute(
                text(
                    "SELECT tablename FROM pg_tables "
                    "WHERE schemaname = 'public' AND tablename <> 'alembic_version'"
                )
            )
            remaining = [row[0] for row in result]
    finally:
        await engine.dispose()

    assert remaining == [], f"downgrade left tables behind: {remaining}"

    await run_alembic(upgrade, sync_url, "head")


@skip_without_database
async def test_the_jsonb_column_is_really_jsonb(migrated_database: str) -> None:
    """The ORM's portable `JsonB` must land as native JSONB, not text or json."""
    engine = create_async_engine(migrated_database)
    try:
        async with engine.connect() as connection:
            result = await connection.execute(
                text(
                    "SELECT data_type FROM information_schema.columns "
                    "WHERE table_name = 'platform_event_log' AND column_name = 'payload'"
                )
            )
            data_type = result.scalar_one()
    finally:
        await engine.dispose()

    assert data_type == "jsonb"
