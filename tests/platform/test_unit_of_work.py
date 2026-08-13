"""The unit of work's central promise: events follow a committed transaction.

Nothing downstream may react to a change the database refused, and nothing may
be left half-written when a use case raises.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import ClassVar

import pytest
from sqlalchemy import select

from gos.kernel.domain.entity import AggregateRoot
from gos.kernel.errors import InfrastructureError
from gos.kernel.events.base import DomainEvent
from gos.kernel.events.bus import InProcessEventBus
from gos.kernel.ids import uuid7
from gos.platform.db.models import PlatformEventLog
from gos.platform.db.session import Database, SqlAlchemyUnitOfWork


@dataclass(frozen=True, kw_only=True)
class ThingHappened(DomainEvent):
    name: ClassVar[str] = "test.thing_happened"
    version: ClassVar[int] = 1

    label: str


class Thing(AggregateRoot):
    def do(self, label: str) -> None:
        self.record_event(ThingHappened(label=label))


def _log_row(**overrides: object) -> PlatformEventLog:
    now = datetime.now(UTC)
    values: dict[str, object] = {
        "event_id": uuid7(),
        "topic": "test.thing_happened.v1",
        "event_name": "test.thing_happened",
        "event_version": 1,
        "occurred_at": now,
        "recorded_at": now,
        "payload": {"label": "x"},
    }
    values.update(overrides)
    return PlatformEventLog(**values)  # type: ignore[arg-type]


async def test_events_are_published_after_a_successful_commit(
    unit_of_work: SqlAlchemyUnitOfWork, event_bus: InProcessEventBus
) -> None:
    published: list[DomainEvent] = []
    event_bus.subscribe(ThingHappened, published.append)

    thing = Thing()
    thing.do("created")

    async with unit_of_work as uow:
        uow.track(thing)
        assert published == [], "events must not escape before the commit"
        await uow.commit()

    assert len(published) == 1
    assert published[0].label == "created"  # type: ignore[attr-defined]


async def test_events_are_discarded_when_the_work_is_rolled_back(
    unit_of_work: SqlAlchemyUnitOfWork, event_bus: InProcessEventBus
) -> None:
    """The whole point: no subscriber sees a change that did not land."""
    published: list[DomainEvent] = []
    event_bus.subscribe(ThingHappened, published.append)

    thing = Thing()
    thing.do("created")

    with pytest.raises(ValueError):
        async with unit_of_work as uow:
            uow.track(thing)
            raise ValueError("the use case failed")

    assert published == []


async def test_leaving_the_block_without_committing_writes_nothing(
    unit_of_work: SqlAlchemyUnitOfWork, database: Database
) -> None:
    async with unit_of_work as uow:
        uow.session.add(_log_row(topic="uncommitted"))

    async with database.session_scope() as session:
        rows = (await session.execute(select(PlatformEventLog))).scalars().all()

    assert rows == []


async def test_a_committed_row_is_visible_afterwards(
    unit_of_work: SqlAlchemyUnitOfWork, database: Database
) -> None:
    async with unit_of_work as uow:
        uow.session.add(_log_row(topic="committed"))
        await uow.commit()

    async with database.session_scope() as session:
        rows = (await session.execute(select(PlatformEventLog))).scalars().all()

    assert [row.topic for row in rows] == ["committed"]


async def test_a_failed_commit_is_reported_as_an_infrastructure_error(
    unit_of_work: SqlAlchemyUnitOfWork,
) -> None:
    """A driver exception must not leak past the infrastructure boundary."""
    duplicate_id = uuid7()

    async with unit_of_work as uow:
        uow.session.add(_log_row(event_id=duplicate_id))
        uow.session.add(_log_row(event_id=duplicate_id))

        with pytest.raises(InfrastructureError):
            await uow.commit()


async def test_using_the_session_outside_the_block_is_refused(
    unit_of_work: SqlAlchemyUnitOfWork,
) -> None:
    with pytest.raises(InfrastructureError, match="not active"):
        _ = unit_of_work.session


async def test_tracking_the_same_aggregate_twice_publishes_once(
    unit_of_work: SqlAlchemyUnitOfWork, event_bus: InProcessEventBus
) -> None:
    published: list[DomainEvent] = []
    event_bus.subscribe(ThingHappened, published.append)

    thing = Thing()
    thing.do("created")

    async with unit_of_work as uow:
        uow.track(thing)
        uow.track(thing)
        await uow.commit()

    assert len(published) == 1
