"""Entities, aggregates and value objects.

These are plain Python objects with no ORM, no framework and no I/O, so a
module's business rules stay executable and testable without starting the
platform (Standard 5). Persistence maps *onto* them from the infrastructure
layer, never the other way round.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from uuid import UUID

from gos.kernel.events.base import DomainEvent
from gos.kernel.ids import uuid7


class ValueObject:
    """Marker for immutable, identity-less domain values.

    Value objects are compared by their attributes, so subclasses should be
    declared as ``@dataclass(frozen=True)``. Two ``Money(10, "USD")`` are the
    same value; two ``User`` with the same name are still different users.
    """

    __slots__ = ()


@dataclass(eq=False)
class Entity:
    """Something with a lifetime and an identity that survives its attributes.

    Equality is identity-based on purpose: a user whose email changed is still
    the same user, and two separately-loaded copies of the same row are the same
    entity.

    Subclasses that are themselves dataclasses **must** pass ``eq=False``::

        @dataclass(eq=False)
        class User(Entity):
            email: str

    A bare ``@dataclass`` generates a field-by-field ``__eq__`` and sets
    ``__hash__`` to ``None``, silently replacing identity equality with value
    equality and making the entity unhashable — a change of meaning with no
    error to warn you about.
    """

    id: UUID = field(default_factory=uuid7)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Entity):
            return NotImplemented
        return type(self) is type(other) and self.id == other.id

    def __hash__(self) -> int:
        return hash((type(self).__name__, self.id))


@dataclass(eq=False)
class AggregateRoot(Entity):
    """The consistency boundary of a change, and the only thing a repository loads.

    An aggregate records the events it caused rather than publishing them
    itself. The domain therefore never touches the event bus, and the events
    only reach subscribers once the unit of work commits — so nothing outside
    ever reacts to a change that was subsequently rolled back.
    """

    _pending_events: list[DomainEvent] = field(default_factory=list, repr=False, compare=False)

    def record_event(self, event: DomainEvent) -> None:
        """Note that `event` happened. It is published on commit, not now."""
        self._pending_events.append(event)

    def pull_events(self) -> list[DomainEvent]:
        """Take the recorded events, leaving the aggregate clean."""
        events = list(self._pending_events)
        self._pending_events.clear()
        return events

    @property
    def has_pending_events(self) -> bool:
        return bool(self._pending_events)
