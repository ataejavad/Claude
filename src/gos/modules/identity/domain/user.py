"""The User aggregate.

Password hashing and verification are deliberately absent from this class.
Standard 5 forbids framework code in the domain, and a hashing algorithm is
exactly that — so `User` stores an opaque `password_hash` string and the
`AuthenticateUser` use case (application layer) is the one that calls the
injected `PasswordHasher` to check it. The domain enforces *who may act*
(status, tenant); it has no opinion on *how a secret is compared*.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from uuid import UUID

from gos.kernel.domain.entity import AggregateRoot
from gos.modules.identity.domain.events import (
    RoleAssigned,
    RoleRevoked,
    UserDisabled,
    UserEnabled,
    UserRegistered,
)


class UserStatus(StrEnum):
    ACTIVE = "active"
    DISABLED = "disabled"


@dataclass(eq=False, kw_only=True)
class User(AggregateRoot):
    tenant_id: UUID
    email: str = ""
    password_hash: str = ""
    display_name: str = ""
    status: UserStatus = UserStatus.ACTIVE
    role_ids: frozenset[UUID] = field(default_factory=frozenset)

    @classmethod
    def register(
        cls,
        *,
        tenant_id: UUID,
        email: str,
        password_hash: str,
        display_name: str,
    ) -> User:
        email = email.strip().lower()
        if "@" not in email:
            raise ValueError("A user requires a valid email address.")
        if not password_hash:
            raise ValueError("A user requires a password hash.")

        user = cls(
            tenant_id=tenant_id,
            email=email,
            password_hash=password_hash,
            display_name=display_name.strip() or email,
        )
        user.record_event(UserRegistered(user_id=user.id, tenant_id=tenant_id, email=email))
        return user

    @property
    def is_active(self) -> bool:
        return self.status is UserStatus.ACTIVE

    def disable(self) -> None:
        if self.status is UserStatus.DISABLED:
            return
        self.status = UserStatus.DISABLED
        self.record_event(UserDisabled(user_id=self.id, tenant_id=self.tenant_id))

    def enable(self) -> None:
        if self.status is UserStatus.ACTIVE:
            return
        self.status = UserStatus.ACTIVE
        self.record_event(UserEnabled(user_id=self.id, tenant_id=self.tenant_id))

    def assign_role(self, role_id: UUID) -> None:
        if role_id in self.role_ids:
            return
        self.role_ids = self.role_ids | {role_id}
        self.record_event(RoleAssigned(user_id=self.id, role_id=role_id, tenant_id=self.tenant_id))

    def revoke_role(self, role_id: UUID) -> None:
        if role_id not in self.role_ids:
            return
        self.role_ids = self.role_ids - {role_id}
        self.record_event(RoleRevoked(user_id=self.id, role_id=role_id, tenant_id=self.tenant_id))
