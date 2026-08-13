from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar
from uuid import UUID

import pytest

from gos.kernel.context import Actor, RequestContext, use_context
from gos.kernel.domain.entity import AggregateRoot
from gos.kernel.events.base import DomainEvent
from gos.kernel.events.bus import InProcessEventBus
from gos.kernel.ids import uuid7


@dataclass(frozen=True, kw_only=True)
class ProjectCreated(DomainEvent):
    name: ClassVar[str] = "project.created"
    version: ClassVar[int] = 1

    project_id: UUID
    title: str


@dataclass(frozen=True, kw_only=True)
class ProjectCreatedV2(DomainEvent):
    name: ClassVar[str] = "project.created"
    version: ClassVar[int] = 2

    project_id: UUID
    title: str
    owner_id: str


class TestDomainEvent:
    def test_topic_carries_name_and_version(self) -> None:
        event = ProjectCreated(project_id=uuid7(), title="Kernel")
        assert event.topic == "project.created.v1"

    def test_payload_excludes_the_envelope(self) -> None:
        project_id = uuid7()
        event = ProjectCreated(project_id=project_id, title="Kernel")

        assert event.payload() == {"project_id": project_id, "title": "Kernel"}

    def test_metadata_is_captured_from_the_ambient_context(self) -> None:
        tenant_id = uuid7()
        context = RequestContext(
            request_id="req-9",
            correlation_id="corr-9",
            actor=Actor(id="user-7"),
            tenant_id=tenant_id,
        )

        with use_context(context):
            event = ProjectCreated(project_id=uuid7(), title="Kernel")

        assert event.metadata.correlation_id == "corr-9"
        assert event.metadata.causation_id == "req-9"
        assert event.metadata.actor_id == "user-7"
        assert event.metadata.tenant_id == tenant_id

    def test_metadata_is_empty_without_a_context(self) -> None:
        event = ProjectCreated(project_id=uuid7(), title="Kernel")

        assert event.metadata.actor_id is None
        assert event.metadata.correlation_id is None

    def test_subclass_must_declare_a_name(self) -> None:
        @dataclass(frozen=True, kw_only=True)
        class Unnamed(DomainEvent):
            pass

        with pytest.raises(TypeError, match="explicit event `name`"):
            Unnamed()


class TestInProcessEventBus:
    async def test_delivers_to_every_subscriber(self) -> None:
        bus = InProcessEventBus()
        seen: list[str] = []

        bus.subscribe(ProjectCreated, lambda e: seen.append(f"sync:{e.topic}"))

        async def async_handler(event: DomainEvent) -> None:
            seen.append(f"async:{event.topic}")

        bus.subscribe(ProjectCreated, async_handler)

        await bus.publish(ProjectCreated(project_id=uuid7(), title="X"))

        assert sorted(seen) == ["async:project.created.v1", "sync:project.created.v1"]

    async def test_versions_are_routed_independently(self) -> None:
        """A v2 consumer must not receive v1 events, or vice versa."""
        bus = InProcessEventBus()
        v1: list[DomainEvent] = []
        v2: list[DomainEvent] = []

        bus.subscribe(ProjectCreated, v1.append)
        bus.subscribe(ProjectCreatedV2, v2.append)

        await bus.publish(ProjectCreated(project_id=uuid7(), title="X"))

        assert len(v1) == 1
        assert v2 == []

    async def test_publishing_with_no_subscriber_is_not_an_error(self) -> None:
        await InProcessEventBus().publish(ProjectCreated(project_id=uuid7(), title="X"))

    async def test_a_failing_handler_does_not_stop_the_others(self) -> None:
        """Subscriber isolation: one broken consumer cannot take down the rest."""
        bus = InProcessEventBus()
        survived: list[str] = []

        def explodes(_event: DomainEvent) -> None:
            raise RuntimeError("handler is broken")

        bus.subscribe(ProjectCreated, explodes)
        bus.subscribe(ProjectCreated, lambda _e: survived.append("ok"))

        await bus.publish(ProjectCreated(project_id=uuid7(), title="X"))

        assert survived == ["ok"]

    async def test_a_failing_handler_does_not_fail_the_publisher(self) -> None:
        bus = InProcessEventBus()

        def explodes(_event: DomainEvent) -> None:
            raise RuntimeError("handler is broken")

        bus.subscribe(ProjectCreated, explodes)

        # Must not raise: the publisher's transaction already committed.
        await bus.publish(ProjectCreated(project_id=uuid7(), title="X"))

    async def test_global_observers_see_every_topic(self) -> None:
        bus = InProcessEventBus()
        observed: list[str] = []

        bus.subscribe_all(lambda e: observed.append(e.topic))

        await bus.publish(ProjectCreated(project_id=uuid7(), title="X"))
        await bus.publish(ProjectCreatedV2(project_id=uuid7(), title="Y", owner_id="u1"))

        assert observed == ["project.created.v1", "project.created.v2"]

    async def test_publish_all_preserves_order(self) -> None:
        bus = InProcessEventBus()
        titles: list[str] = []

        bus.subscribe(ProjectCreated, lambda e: titles.append(e.title))  # type: ignore[attr-defined]

        await bus.publish_all(
            [
                ProjectCreated(project_id=uuid7(), title="first"),
                ProjectCreated(project_id=uuid7(), title="second"),
            ]
        )

        assert titles == ["first", "second"]


class Project(AggregateRoot):
    """A minimal aggregate, for exercising event recording."""

    def create(self, title: str) -> None:
        self.record_event(ProjectCreated(project_id=self.id, title=title))


class TestAggregateEventRecording:
    def test_recorded_events_are_not_published_by_the_aggregate(self) -> None:
        project = Project()
        project.create("Kernel")

        assert project.has_pending_events

    def test_pulling_events_empties_the_aggregate(self) -> None:
        project = Project()
        project.create("Kernel")

        events = project.pull_events()

        assert len(events) == 1
        assert not project.has_pending_events
        assert project.pull_events() == []
