"""Persistence contracts.

The application layer coordinates work through a `UnitOfWork` and reaches data
through `Repository` interfaces that the *domain* owns and the *infrastructure*
implements. That inversion is what lets `CreateProjectUseCase` be unit-tested
against an in-memory repository with no database running (Standard 6).
"""

from __future__ import annotations

from collections.abc import Sequence
from types import TracebackType
from typing import Protocol, TypeVar, runtime_checkable
from uuid import UUID

from gos.kernel.domain.entity import AggregateRoot
from gos.kernel.events.base import DomainEvent

A = TypeVar("A", bound=AggregateRoot)


@runtime_checkable
class Repository(Protocol[A]):
    """Collection-like access to one aggregate type.

    A repository loads and stores whole aggregates. It deliberately exposes no
    query language: a use case that needs a projection asks a read model for it
    rather than assembling SQL through the write side.
    """

    async def get(self, entity_id: UUID) -> A | None:
        """The aggregate, or ``None`` if it does not exist for this tenant."""
        ...

    async def add(self, entity: A) -> None:
        """Register a new aggregate for insertion on commit."""
        ...

    async def remove(self, entity: A) -> None:
        """Register an aggregate for deletion on commit."""
        ...


@runtime_checkable
class UnitOfWork(Protocol):
    """One business transaction, and the events it produced.

    Used as an async context manager. Leaving the block without an explicit
    `commit()` rolls back — a use case that raises cannot half-apply a change,
    and it cannot leak events for work that never landed:

        async with uow:
            project = await uow.projects.get(project_id)
            project.rename(new_title)
            await uow.commit()

    `commit()` is what flushes the aggregates' recorded events to the bus, after
    the transaction has durably committed.
    """

    async def __aenter__(self) -> UnitOfWork: ...

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None: ...

    async def commit(self) -> None:
        """Persist the transaction, then publish the collected domain events."""
        ...

    async def rollback(self) -> None:
        """Abandon the transaction and discard its pending events."""
        ...

    def collect_events(self) -> Sequence[DomainEvent]:
        """Take the events recorded by aggregates touched in this transaction."""
        ...
