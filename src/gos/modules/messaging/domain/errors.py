"""Messaging-specific errors, subclassing the kernel's taxonomy."""

from __future__ import annotations

from gos.kernel.errors import ExternalServiceError


class MatrixProvisioningError(ExternalServiceError):
    """Synapse was unreachable, timed out, or answered unusably while
    provisioning or authenticating a Matrix session for the caller.

    Maps to 502 (`ExternalServiceError`'s status) — messaging becomes
    unavailable, not the platform (Standard 32). The real cause is logged by
    the API error handler; this error's own message stays generic, since
    anything more specific would be a Synapse implementation detail leaking
    through a public API (Standard 11).
    """

    code = "matrix_provisioning_failed"
