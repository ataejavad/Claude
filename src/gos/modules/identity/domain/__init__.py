"""Business rules for tenants, users and roles. No HTTP, no SQL, no JWT."""

from gos.modules.identity.domain.errors import (
    EmailAlreadyRegisteredError,
    InvalidCredentialsError,
    RoleNameConflictError,
    SlugAlreadyTakenError,
    TenantNotFoundError,
    TenantSuspendedError,
    UserDisabledError,
    UserNotFoundError,
)
from gos.modules.identity.domain.permissions import is_well_formed_permission
from gos.modules.identity.domain.role import Role
from gos.modules.identity.domain.tenant import Tenant, TenantStatus
from gos.modules.identity.domain.user import User, UserStatus

__all__ = [
    "EmailAlreadyRegisteredError",
    "InvalidCredentialsError",
    "Role",
    "RoleNameConflictError",
    "SlugAlreadyTakenError",
    "Tenant",
    "TenantNotFoundError",
    "TenantStatus",
    "TenantSuspendedError",
    "User",
    "UserDisabledError",
    "UserNotFoundError",
    "UserStatus",
    "is_well_formed_permission",
]
