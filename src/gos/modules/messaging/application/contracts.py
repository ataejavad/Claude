"""Interfaces the application layer needs, implemented by infrastructure.

Kept local to this module rather than promoted to `kernel/contracts/`:
nothing outside messaging needs to talk to a Matrix homeserver.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class MatrixSession:
    """What the frontend needs to connect `matrix-js-sdk` directly to
    Synapse — after this is handed back, the GOS backend is not involved in
    another single messaging request for the lifetime of the session."""

    homeserver_url: str
    user_id: str
    access_token: str
    device_id: str


@runtime_checkable
class MatrixAdminClient(Protocol):
    """Synapse's admin API, narrowed to the two calls messaging needs."""

    async def register_user(self, *, localpart: str, display_name: str) -> str:
        """Idempotently ensure a Matrix account exists for `localpart` via
        Synapse's shared-secret registration API. An already-registered
        account is treated as success, not an error — provisioning has no
        state of its own to check first. Returns the full Matrix user id."""
        ...

    async def login_as_user(
        self, matrix_user_id: str, *, device_display_name: str
    ) -> MatrixSession:
        """Mint a fresh access token for `matrix_user_id` via Synapse's admin
        'login as user' API — no password needed for the target user, since
        GOS is the caller's real identity provider, not Matrix."""
        ...
