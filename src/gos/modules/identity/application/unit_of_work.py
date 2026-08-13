"""The identity module's unit of work.

Mirrors `kernel.contracts.UnitOfWork` but adds the module's own repositories as
attributes, already bound to the transaction's session. A use case reaches
`uow.users`, `uow.tenants`, `uow.roles` — it constructs no repository itself and
imports no SQLAlchemy class, which is what keeps it depending on an interface
rather than PostgreSQL (Standard 3, Standard 6).
"""

from __future__ import annotations

from types import TracebackType
from typing import Protocol, runtime_checkable

from gos.kernel.domain.entity import AggregateRoot
from gos.modules.identity.domain.repositories import (
    RoleRepository,
    TenantRepository,
    UserRepository,
)


@runtime_checkable
class IdentityUnitOfWork(Protocol):
    tenants: TenantRepository
    users: UserRepository
    roles: RoleRepository

    async def __aenter__(self) -> IdentityUnitOfWork: ...

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None: ...

    async def commit(self) -> None: ...

    async def rollback(self) -> None: ...

    def track(self, aggregate: AggregateRoot) -> None:
        """Watch `aggregate` so its recorded events publish on commit."""
        ...
