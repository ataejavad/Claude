"""Secret storage contract.

Secrets are kept apart from ordinary configuration (Standard 25) and are read
through this interface so that the backing store — environment, Vault, a cloud
secret manager — can change without touching the code that needs a credential.

Note what the interface does *not* offer: enumeration. Nothing in the platform
has a legitimate reason to list every secret it can reach, and not providing the
capability is stronger than documenting that it should not be used.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class SecretStore(Protocol):
    """Read access to named secrets."""

    async def get(self, name: str) -> str:
        """The secret's value. Raises `NotFoundError` if it is not configured."""
        ...

    async def try_get(self, name: str) -> str | None:
        """The secret's value, or ``None`` when it is optional and unset."""
        ...
