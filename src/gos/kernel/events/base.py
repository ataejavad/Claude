"""Domain events.

Standard 23 requires events to be explicit, versioned, documented, small and
stable. That is enforced structurally here: every event declares a `name` and a
`version` as class attributes, and the payload is whatever the subclass adds as
fields. Consumers match on `(name, version)` and never on the producing class,
so a producer can be rewritten without touching its consumers.

Envelope metadata — event id, timestamp, causing request, actor, tenant — is
captured automatically from the ambient context so that an event carries its
provenance without the publisher restating it.
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from datetime import UTC, datetime
from typing import Any, ClassVar
from uuid import UUID

from gos.kernel.context import current_context
from gos.kernel.ids import uuid7


@dataclass(frozen=True, slots=True)
class EventMetadata:
    """Provenance of a single event occurrence."""

    event_id: UUID = field(default_factory=uuid7)
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    correlation_id: str | None = None
    causation_id: str | None = None
    actor_id: str | None = None
    tenant_id: UUID | None = None

    @classmethod
    def from_context(cls) -> EventMetadata:
        """Capture metadata from the ambient request context."""
        ctx = current_context()
        if ctx is None:
            return cls()
        return cls(
            correlation_id=ctx.correlation_id,
            causation_id=ctx.request_id,
            actor_id=ctx.actor.id,
            tenant_id=ctx.tenant_id,
        )


@dataclass(frozen=True, kw_only=True)
class DomainEvent:
    """Base class for everything published on the event bus.

    Subclasses declare their contract:

        @dataclass(frozen=True, kw_only=True)
        class ProjectCreated(DomainEvent):
            name: ClassVar[str] = "project.created"
            version: ClassVar[int] = 1

            project_id: UUID
            title: str

    Adding an optional field is a compatible change. Removing or retyping a
    field is not: publish a new `version` alongside the old one and retire the
    old one once consumers have migrated (Standard 35).
    """

    name: ClassVar[str] = "domain.event"
    version: ClassVar[int] = 1

    metadata: EventMetadata = field(default_factory=EventMetadata.from_context)

    @property
    def topic(self) -> str:
        """Routing key for this event: ``project.created.v1``."""
        return f"{self.name}.v{self.version}"

    def payload(self) -> dict[str, Any]:
        """The event's own fields, excluding the envelope."""
        return {f.name: getattr(self, f.name) for f in fields(self) if f.name != "metadata"}

    def __post_init__(self) -> None:
        if type(self) is not DomainEvent and type(self).name == DomainEvent.name:
            raise TypeError(f"{type(self).__name__} must declare an explicit event `name`")
