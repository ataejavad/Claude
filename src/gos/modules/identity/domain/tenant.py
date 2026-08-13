"""The Tenant aggregate.

Principle 11 and ADR-0005: tenancy is enforced starting in this module. A
tenant is the isolation boundary everything else in the platform will
eventually be scoped to — every other aggregate here carries a `tenant_id`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

from gos.kernel.domain.entity import AggregateRoot
from gos.modules.identity.domain.events import TenantCreated

_SLUG_PATTERN = re.compile(r"^[a-z][a-z0-9-]{1,62}[a-z0-9]$")
"""Used in login requests and, eventually, subdomains — kept URL- and
DNS-label-safe rather than accepting arbitrary tenant names."""


class TenantStatus(StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"


@dataclass(eq=False, kw_only=True)
class Tenant(AggregateRoot):
    name: str = ""
    slug: str = ""
    status: TenantStatus = TenantStatus.ACTIVE

    @classmethod
    def create(cls, *, name: str, slug: str) -> Tenant:
        name = name.strip()
        if not name:
            raise ValueError("Tenant name must not be empty.")
        if not _SLUG_PATTERN.match(slug):
            raise ValueError(
                "Tenant slug must be 3-64 lowercase letters, digits or hyphens, "
                "starting with a letter and not ending in a hyphen."
            )

        tenant = cls(name=name, slug=slug)
        tenant.record_event(TenantCreated(tenant_id=tenant.id, slug=slug, tenant_name=name))
        return tenant

    @property
    def is_active(self) -> bool:
        return self.status is TenantStatus.ACTIVE

    def suspend(self) -> None:
        self.status = TenantStatus.SUSPENDED

    def activate(self) -> None:
        self.status = TenantStatus.ACTIVE
