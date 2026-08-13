"""Identity-specific errors, subclassing the kernel's taxonomy.

Subclassing rather than reusing the base classes directly means the API layer
still maps them correctly via `status_for`'s MRO walk (kernel/api/errors.py),
while callers who care can match on the specific `code`.
"""

from __future__ import annotations

from gos.kernel.errors import AuthenticationError, ConflictError, DomainRuleError, NotFoundError


class TenantNotFoundError(NotFoundError):
    code = "tenant_not_found"


class UserNotFoundError(NotFoundError):
    code = "user_not_found"


class RoleNotFoundError(NotFoundError):
    code = "role_not_found"


class SlugAlreadyTakenError(ConflictError):
    code = "tenant_slug_taken"


class EmailAlreadyRegisteredError(ConflictError):
    code = "email_already_registered"


class RoleNameConflictError(ConflictError):
    code = "role_name_taken"


class InvalidCredentialsError(AuthenticationError):
    """Deliberately identical whether the email or the password was wrong.

    Distinguishing the two in the response would let a caller enumerate which
    emails are registered — the message never says which half failed.
    """

    code = "invalid_credentials"


class TenantSuspendedError(AuthenticationError):
    code = "tenant_suspended"


class UserDisabledError(AuthenticationError):
    code = "user_disabled"


class InvalidTokenError(AuthenticationError):
    code = "invalid_token"


class MalformedPermissionError(DomainRuleError):
    code = "malformed_permission"
