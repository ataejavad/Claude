"""Engine, sessions, and the unit of work.

`SqlAlchemyUnitOfWork` is where the promise made in `AggregateRoot.record_event`
is kept: events are published *after* the database transaction commits, never
before. If the commit fails, the events are discarded along with the changes
that would have justified them, and nothing downstream reacts to a change that
did not happen.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from types import TracebackType
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool, StaticPool

from gos.kernel.config import DatabaseSettings
from gos.kernel.domain.entity import AggregateRoot
from gos.kernel.errors import InfrastructureError
from gos.kernel.events.base import DomainEvent
from gos.kernel.events.bus import EventBus
from gos.kernel.logging import get_logger

logger = get_logger(__name__)


def _pool_options(dsn: str, settings: DatabaseSettings) -> dict[str, Any]:
    """Pooling appropriate to the backing engine.

    PostgreSQL gets a real pool. SQLite — which only the test suite uses — gets
    a `StaticPool`, because an in-memory SQLite database lives *inside* its
    connection: hand out a second connection and the schema created on the first
    is simply not there.
    """
    if not dsn.startswith("sqlite"):
        return {
            "pool_size": settings.pool_size,
            "max_overflow": settings.max_overflow,
            "pool_timeout": settings.pool_timeout_seconds,
            "pool_pre_ping": True,
            "pool_recycle": 1800,
        }

    if ":memory:" in dsn or "mode=memory" in dsn:
        return {
            "poolclass": StaticPool,
            "connect_args": {"check_same_thread": False},
        }

    return {"poolclass": NullPool}


class Database:
    """Owns the engine and hands out sessions.

    One instance per process, created at startup and disposed at shutdown, so
    that connection pooling actually pools.
    """

    def __init__(self, settings: DatabaseSettings) -> None:
        self._settings = settings
        self._engine: AsyncEngine | None = None
        self._session_factory: async_sessionmaker[AsyncSession] | None = None

    # -- lifecycle ----------------------------------------------------------

    def connect(self) -> None:
        """Create the engine. Cheap: no connection is opened until first use."""
        if self._engine is not None:
            return

        dsn = self._settings.dsn
        self._engine = create_async_engine(
            dsn, echo=self._settings.echo, **_pool_options(dsn, self._settings)
        )
        self._session_factory = async_sessionmaker(
            bind=self._engine,
            expire_on_commit=False,
            autoflush=False,
        )
        logger.info("database_engine_created", dialect=dsn.split("://", 1)[0])

    async def disconnect(self) -> None:
        """Dispose the engine and close pooled connections."""
        if self._engine is not None:
            await self._engine.dispose()
            self._engine = None
            self._session_factory = None
            logger.info("database_engine_disposed")

    @property
    def engine(self) -> AsyncEngine:
        if self._engine is None:
            raise InfrastructureError("Database.connect() has not been called.")
        return self._engine

    def session(self) -> AsyncSession:
        """A new session. The caller owns closing it."""
        if self._session_factory is None:
            raise InfrastructureError("Database.connect() has not been called.")
        return self._session_factory()

    @asynccontextmanager
    async def session_scope(self) -> AsyncIterator[AsyncSession]:
        """A session that is always closed, for read-only work."""
        session = self.session()
        try:
            yield session
        finally:
            await session.close()

    # -- health -------------------------------------------------------------

    async def ping(self) -> bool:
        """Whether a connection can be acquired and a trivial query answered.

        Answers with `False` rather than raising, including when the engine was
        never created or has been disposed: this feeds a readiness probe, and a
        probe that raises tells the orchestrator nothing useful.
        """
        if self._engine is None:
            return False

        try:
            async with self._engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
        except (SQLAlchemyError, OSError) as exc:
            logger.warning("database_ping_failed", error=str(exc))
            return False
        return True


class SqlAlchemyUnitOfWork:
    """One transaction, plus the events it produced.

    Satisfies `kernel.contracts.UnitOfWork`. Exiting the block without a
    `commit()` rolls back, so a use case that raises part-way through cannot
    leave a partial write behind.
    """

    def __init__(self, database: Database, event_bus: EventBus) -> None:
        self._database = database
        self._event_bus = event_bus
        self._session: AsyncSession | None = None
        self._tracked: list[AggregateRoot] = []

    @property
    def session(self) -> AsyncSession:
        if self._session is None:
            raise InfrastructureError(
                "The unit of work is not active. Use it as `async with uow:`."
            )
        return self._session

    async def __aenter__(self) -> SqlAlchemyUnitOfWork:
        self._session = self._database.session()
        self._tracked = []
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        try:
            if exc_type is not None:
                await self.rollback()
        finally:
            if self._session is not None:
                await self._session.close()
                self._session = None
            self._tracked = []

    def track(self, aggregate: AggregateRoot) -> None:
        """Watch `aggregate` so its recorded events are published on commit."""
        if aggregate not in self._tracked:
            self._tracked.append(aggregate)

    def collect_events(self) -> Sequence[DomainEvent]:
        """Take the events recorded by every tracked aggregate."""
        events: list[DomainEvent] = []
        for aggregate in self._tracked:
            events.extend(aggregate.pull_events())
        return events

    async def commit(self) -> None:
        """Commit the transaction, then publish the events it produced."""
        try:
            await self.session.commit()
        except SQLAlchemyError as exc:
            await self.rollback()
            raise InfrastructureError("The transaction could not be committed.", cause=exc) from exc

        events = self.collect_events()
        if events:
            # After the commit on purpose: a subscriber must never observe a
            # change that the database then refuses. The trade is that a crash
            # between the two loses the notification — acceptable while the bus
            # is in-process, and the reason a broker-backed bus will need an
            # outbox table rather than this call site.
            await self._event_bus.publish_all(events)

    async def rollback(self) -> None:
        """Abandon the transaction and drop its pending events."""
        if self._session is not None:
            await self._session.rollback()
        for aggregate in self._tracked:
            aggregate.pull_events()
