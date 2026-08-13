from __future__ import annotations

from dataclasses import dataclass, field
from typing import ClassVar
from uuid import UUID

from sqlalchemy import select

from gos.kernel.context import Actor, RequestContext, use_context
from gos.kernel.events.base import DomainEvent
from gos.kernel.events.bus import InProcessEventBus
from gos.kernel.ids import uuid7
from gos.platform.db.models import PlatformEventLog
from gos.platform.db.session import Database
from gos.platform.observability.event_log import EventLogRecorder


@dataclass(frozen=True, kw_only=True)
class ProjectCreated(DomainEvent):
    name: ClassVar[str] = "project.created"
    version: ClassVar[int] = 1

    project_id: UUID
    title: str


@dataclass(frozen=True, kw_only=True)
class Unserialisable(DomainEvent):
    name: ClassVar[str] = "test.unserialisable"
    version: ClassVar[int] = 1

    blob: object = field(default_factory=object)


async def _entries(database: Database) -> list[PlatformEventLog]:
    async with database.session_scope() as session:
        result = await session.execute(select(PlatformEventLog))
        return list(result.scalars().all())


async def test_a_published_event_is_journalled(database: Database) -> None:
    bus = InProcessEventBus()
    bus.subscribe_all(EventLogRecorder(database))

    project_id = uuid7()
    await bus.publish(ProjectCreated(project_id=project_id, title="Kernel"))

    entries = await _entries(database)

    assert len(entries) == 1
    entry = entries[0]
    assert entry.topic == "project.created.v1"
    assert entry.event_name == "project.created"
    assert entry.event_version == 1
    assert entry.payload == {"project_id": str(project_id), "title": "Kernel"}
    assert entry.error is None


async def test_the_journal_records_who_and_under_which_request(database: Database) -> None:
    tenant_id = uuid7()
    context = RequestContext(
        request_id="req-1",
        correlation_id="corr-1",
        actor=Actor(id="user-42"),
        tenant_id=tenant_id,
    )

    bus = InProcessEventBus()
    bus.subscribe_all(EventLogRecorder(database))

    with use_context(context):
        await bus.publish(ProjectCreated(project_id=uuid7(), title="Kernel"))

    entry = (await _entries(database))[0]

    assert entry.actor_id == "user-42"
    assert entry.correlation_id == "corr-1"
    assert entry.causation_id == "req-1"
    assert entry.tenant_id == tenant_id


async def test_a_redelivered_event_is_not_journalled_twice(database: Database) -> None:
    """A broker-backed bus will redeliver; the journal must stay idempotent."""
    recorder = EventLogRecorder(database)
    event = ProjectCreated(project_id=uuid7(), title="Kernel")

    await recorder.record(event)
    await recorder.record(event)

    assert len(await _entries(database)) == 1


async def test_a_field_json_cannot_express_falls_back_to_its_repr(
    database: Database,
) -> None:
    """Losing the details is bad; losing the fact that it happened is worse."""
    recorder = EventLogRecorder(database)

    await recorder.record(Unserialisable())

    entry = (await _entries(database))[0]
    assert entry.topic == "test.unserialisable.v1"
    assert "object object at" in entry.payload["blob"]
    assert entry.error is None


async def test_an_oversized_payload_is_dropped_but_the_event_is_kept(
    database: Database,
) -> None:
    """One fat event must not be allowed to bloat the journal."""
    recorder = EventLogRecorder(database)

    await recorder.record(ProjectCreated(project_id=uuid7(), title="x" * 100_000))

    entry = (await _entries(database))[0]
    assert entry.payload == {}
    assert entry.error is not None
    assert "exceeded" in entry.error


async def test_journal_failure_does_not_propagate_to_the_publisher(
    database: Database,
) -> None:
    """The audit trail may degrade; committed business work may not be undone."""
    await database.disconnect()
    recorder = EventLogRecorder(database)

    # Raising here would surface a logging failure as a business failure.
    try:
        await recorder.record(ProjectCreated(project_id=uuid7(), title="Kernel"))
    except Exception as exc:  # pragma: no cover - the assertion is the point
        raise AssertionError(f"the recorder must swallow its own failures: {exc}") from exc
