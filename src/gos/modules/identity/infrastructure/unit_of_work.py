"""The concrete `IdentityUnitOfWork`: the kernel's unit of work, plus this
module's repositories bound to its session."""

from __future__ import annotations

from types import TracebackType

from gos.kernel.domain.entity import AggregateRoot
from gos.kernel.events.bus import EventBus
from gos.modules.identity.domain.repositories import (
    RoleRepository,
    TenantRepository,
    UserRepository,
)
from gos.modules.identity.infrastructure.repositories import (
    SqlAlchemyRoleRepository,
    SqlAlchemyTenantRepository,
    SqlAlchemyUserRepository,
)
from gos.platform.db.session import Database, SqlAlchemyUnitOfWork


class SqlAlchemyIdentityUnitOfWork:
    """Satisfies `application.unit_of_work.IdentityUnitOfWork`."""

    tenants: TenantRepository
    users: UserRepository
    roles: RoleRepository

    def __init__(self, database: Database, event_bus: EventBus) -> None:
        self._inner = SqlAlchemyUnitOfWork(database, event_bus)

    async def __aenter__(self) -> SqlAlchemyIdentityUnitOfWork:
        await self._inner.__aenter__()
        self.tenants = SqlAlchemyTenantRepository(self._inner.session)
        self.users = SqlAlchemyUserRepository(self._inner.session)
        self.roles = SqlAlchemyRoleRepository(self._inner.session)
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self._inner.__aexit__(exc_type, exc, tb)

    async def commit(self) -> None:
        await self._inner.commit()

    async def rollback(self) -> None:
        await self._inner.rollback()

    def track(self, aggregate: AggregateRoot) -> None:
        self._inner.track(aggregate)
