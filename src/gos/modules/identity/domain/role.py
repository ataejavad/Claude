"""The Role aggregate: a named, tenant-scoped bundle of permission strings."""

from __future__ import annotations

from dataclasses import dataclass, field
from uuid import UUID

from gos.kernel.domain.entity import AggregateRoot
from gos.modules.identity.domain.events import RoleCreated
from gos.modules.identity.domain.permissions import is_well_formed_permission


@dataclass(eq=False, kw_only=True)
class Role(AggregateRoot):
    tenant_id: UUID
    name: str = ""
    permissions: frozenset[str] = field(default_factory=frozenset)

    @classmethod
    def create(cls, *, tenant_id: UUID, name: str, permissions: frozenset[str]) -> Role:
        name = name.strip()
        if not name:
            raise ValueError("A role requires a name.")

        malformed = sorted(p for p in permissions if not is_well_formed_permission(p))
        if malformed:
            raise ValueError(
                f"Permissions must be 'resource.action' strings: {', '.join(malformed)}"
            )

        role = cls(tenant_id=tenant_id, name=name, permissions=permissions)
        role.record_event(
            RoleCreated(
                role_id=role.id,
                tenant_id=tenant_id,
                role_name=name,
                permissions=tuple(sorted(permissions)),
            )
        )
        return role
