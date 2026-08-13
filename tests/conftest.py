"""Shared fixtures.

The suite runs against SQLite in-memory by default so that `pytest` needs no
running server: a test that requires a real database is marked `requires_db` and
skipped when one is not reachable. That keeps the fast feedback loop fast
without pretending SQLite is PostgreSQL — the Postgres-specific behaviour is
covered by the marked tests in CI, where a server is available.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from gos.api.app import create_app
from gos.bootstrap import Platform, build_container
from gos.kernel.clock import Clock, FrozenClock
from gos.kernel.config import ApiSettings, DatabaseSettings, Environment, Settings
from gos.kernel.container import Container
from gos.kernel.events.bus import EventBus, InProcessEventBus
from gos.platform.db.base import Base
from gos.platform.db.session import Database, SqlAlchemyUnitOfWork

SQLITE_MEMORY_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture
def settings() -> Settings:
    """Test settings backed by an in-memory database."""
    return Settings(
        app_name="gos-kernel-test",
        environment=Environment.TEST,
        debug=True,
        log_level="WARNING",
        log_format="console",
        database=DatabaseSettings(url=SQLITE_MEMORY_URL),
        api=ApiSettings(docs_enabled=True),
    )


@pytest.fixture
def event_bus() -> InProcessEventBus:
    return InProcessEventBus()


@pytest.fixture
def clock() -> FrozenClock:
    return FrozenClock()


@pytest.fixture
async def database(settings: Settings) -> AsyncIterator[Database]:
    """A connected database with the schema created.

    Built from the metadata rather than by running migrations, because the two
    answer different questions: this fixture tests the code against the models,
    while the `requires_db` migration test checks that the migrations produce
    those same models.
    """
    db = Database(settings.database)
    db.connect()

    async with db.engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    yield db

    await db.disconnect()


@pytest.fixture
def container(
    settings: Settings, database: Database, event_bus: InProcessEventBus, clock: FrozenClock
) -> Container:
    """A container wired for tests: real bus, frozen clock, in-memory database."""
    c = Container()
    c.register(Settings, settings)
    c.register(Clock, clock)
    c.register(EventBus, event_bus)
    c.register(Database, database)
    return c


@pytest.fixture
def unit_of_work(database: Database, event_bus: InProcessEventBus) -> SqlAlchemyUnitOfWork:
    return SqlAlchemyUnitOfWork(database, event_bus)


@pytest.fixture
def platform(settings: Settings, container: Container) -> Platform:
    return Platform(settings=settings, container=container, modules=[])


@pytest.fixture
async def client(settings: Settings, platform: Platform) -> AsyncIterator[AsyncClient]:
    """An HTTP client bound to the app, with the lifespan actually run.

    Starlette's own lifespan context is used rather than a helper library:
    startup and shutdown must run for real, and one line of standard API is
    worth less maintenance than a dependency (Standard 42).
    """
    app = create_app(settings=settings, platform=platform)
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as http:
            yield http


@pytest.fixture
def wired_container() -> Container:
    """A container built by the real composition root, for bootstrap tests."""
    return build_container(
        Settings(
            environment=Environment.TEST,
            log_level="WARNING",
            database=DatabaseSettings(url=SQLITE_MEMORY_URL),
        )
    )


def postgres_url() -> str | None:
    """The Postgres URL for `requires_db` tests, if the environment provides one."""
    return os.environ.get("GOS_TEST_DATABASE_URL")


def matrix_url() -> str | None:
    """The Synapse base URL for `requires_matrix` tests, if the environment
    provides one."""
    return os.environ.get("GOS_TEST_MATRIX_BASE_URL")
