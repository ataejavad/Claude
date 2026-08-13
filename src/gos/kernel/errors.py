"""The platform error taxonomy.

Standard 29 requires errors to be explicit and classified, and forbids internal
implementation details from leaking through public APIs. Every error therefore
carries three things:

* a stable machine-readable ``code`` that clients may branch on,
* a ``message`` safe to show to the caller,
* an optional ``details`` mapping for structured, still-safe context.

Anything unsafe to expose (a driver message, a stack frame, a query) belongs in
the log record, never in the error payload.
"""

from __future__ import annotations

from typing import Any


class GosError(Exception):
    """Base class for every error the platform raises deliberately.

    An exception that is not a `GosError` is by definition unexpected: the API
    layer maps it to a generic 500 and logs it at ERROR with the traceback.
    """

    code: str = "internal_error"
    """Stable identifier for this class of failure. Part of the public contract."""

    def __init__(
        self,
        message: str,
        *,
        details: dict[str, Any] | None = None,
        cause: Exception | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.details: dict[str, Any] = details or {}
        self.__cause__ = cause

    def __repr__(self) -> str:
        return f"{type(self).__name__}(code={self.code!r}, message={self.message!r})"


# --- Caller-side failures --------------------------------------------------


class ValidationError(GosError):
    """The request was structurally or semantically invalid."""

    code = "validation_error"


class AuthenticationError(GosError):
    """The caller's identity could not be established. Answers "who are you?"."""

    code = "authentication_error"


class AuthorizationError(GosError):
    """The caller is known but not permitted. Answers "what may you do?"."""

    code = "authorization_error"


class NotFoundError(GosError):
    """The addressed resource does not exist, or is not visible to this tenant."""

    code = "not_found"


class ConflictError(GosError):
    """The operation contradicts the current state (uniqueness, version, lifecycle)."""

    code = "conflict"


class RateLimitError(GosError):
    """The caller exceeded an allowance."""

    code = "rate_limited"


# --- Platform-side failures ------------------------------------------------


class DomainRuleError(GosError):
    """A business invariant rejected the operation.

    Raised from the domain layer, which knows nothing about HTTP; the API layer
    is responsible for choosing a status code.
    """

    code = "domain_rule_violation"


class ExternalServiceError(GosError):
    """A third-party system failed, timed out, or answered unusably (Standard 44)."""

    code = "external_service_error"


class ExecutionError(GosError):
    """Externally executed software failed, hung, or exceeded its limits (Standard 45)."""

    code = "execution_error"


class InfrastructureError(GosError):
    """A platform-owned dependency (database, cache, broker, storage) failed."""

    code = "infrastructure_error"


class ConfigurationError(GosError):
    """The platform is misconfigured. Usually fatal at startup."""

    code = "configuration_error"


class NotImplementedCapabilityError(GosError):
    """A declared capability has no implementation bound in this deployment."""

    code = "capability_not_implemented"
