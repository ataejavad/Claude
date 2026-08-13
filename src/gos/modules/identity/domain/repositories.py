"""Repository interfaces the application layer depends on.

Structural (Protocol), not inherited — the infrastructure layer's SQLAlchemy
implementations satisfy these by shape and never import this module, keeping
the dependency arrow pointed inward (Standard 3).
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable
from uuid import UUID

from gos.modules.identity.domain.role import Role
from gos.modules.identity.domain.tenant import Tenant
from gos.modules.identity.domain.user import User


@runtime_checkable
class TenantRepository(Protocol):
    async def get(self, tenant_id: UUID) -> Tenant | None: ...
    async def get_by_slug(self, slug: str) -> Tenant | None: ...
    async def add(self, tenant: Tenant) -> None: ...


@runtime_checkable
class UserRepository(Protocol):
    async def get(self, user_id: UUID) -> User | None: ...
    async def get_by_email(self, tenant_id: UUID, email: str) -> User | None: ...
    async def list_for_tenant(self, tenant_id: UUID) -> list[User]: ...
    async def add(self, user: User) -> None: ...


@runtime_checkable
class RoleRepository(Protocol):
    async def get(self, role_id: UUID) -> Role | None: ...
    async def get_by_name(self, tenant_id: UUID, name: str) -> Role | None: ...
    async def list_for_tenant(self, tenant_id: UUID) -> list[Role]: ...
    async def add(self, role: Role) -> None: ...
