"""Domain events raised by the identity module's aggregates.

Every one of these lands in the platform event journal automatically
(`platform.observability.event_log`), which is what gives this module its
audit trail for free — Standard 28 asks for security-sensitive actions to
produce audit records, and here that is a consequence of ADR-0006 rather than
a separate mechanism to build and keep in sync.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar
from uuid import UUID

from gos.kernel.events.base import DomainEvent


@dataclass(frozen=True, kw_only=True)
class TenantCreated(DomainEvent):
    name: ClassVar[str] = "identity.tenant_created"
    version: ClassVar[int] = 1

    tenant_id: UUID
    slug: str
    tenant_name: str


@dataclass(frozen=True, kw_only=True)
class UserRegistered(DomainEvent):
    name: ClassVar[str] = "identity.user_registered"
    version: ClassVar[int] = 1

    user_id: UUID
    tenant_id: UUID
    email: str


@dataclass(frozen=True, kw_only=True)
class UserAuthenticated(DomainEvent):
    name: ClassVar[str] = "identity.user_authenticated"
    version: ClassVar[int] = 1

    user_id: UUID
    tenant_id: UUID


@dataclass(frozen=True, kw_only=True)
class UserAuthenticationFailed(DomainEvent):
    """Raised for a wrong password *and* an unknown email, identically.

    Recorded so repeated failures are visible in the audit trail (Standard 28)
    without the event itself revealing which half of the credential pair was
    wrong — the same non-disclosure `InvalidCredentialsError` gives the caller.
    """

    name: ClassVar[str] = "identity.user_authentication_failed"
    version: ClassVar[int] = 1

    tenant_slug: str
    email: str


@dataclass(frozen=True, kw_only=True)
class UserDisabled(DomainEvent):
    name: ClassVar[str] = "identity.user_disabled"
    version: ClassVar[int] = 1

    user_id: UUID
    tenant_id: UUID


@dataclass(frozen=True, kw_only=True)
class UserEnabled(DomainEvent):
    name: ClassVar[str] = "identity.user_enabled"
    version: ClassVar[int] = 1

    user_id: UUID
    tenant_id: UUID


@dataclass(frozen=True, kw_only=True)
class RoleCreated(DomainEvent):
    name: ClassVar[str] = "identity.role_created"
    version: ClassVar[int] = 1

    role_id: UUID
    tenant_id: UUID
    role_name: str
    permissions: tuple[str, ...]


@dataclass(frozen=True, kw_only=True)
class RoleAssigned(DomainEvent):
    name: ClassVar[str] = "identity.role_assigned"
    version: ClassVar[int] = 1

    user_id: UUID
    role_id: UUID
    tenant_id: UUID


@dataclass(frozen=True, kw_only=True)
class RoleRevoked(DomainEvent):
    name: ClassVar[str] = "identity.role_revoked"
    version: ClassVar[int] = 1

    user_id: UUID
    role_id: UUID
    tenant_id: UUID


@dataclass(frozen=True, kw_only=True)
class RefreshTokenIssued(DomainEvent):
    name: ClassVar[str] = "identity.refresh_token_issued"
    version: ClassVar[int] = 1

    user_id: UUID
    tenant_id: UUID
    token_id: UUID


@dataclass(frozen=True, kw_only=True)
class RefreshTokenRevoked(DomainEvent):
    name: ClassVar[str] = "identity.refresh_token_revoked"
    version: ClassVar[int] = 1

    user_id: UUID
    tenant_id: UUID
    token_id: UUID
