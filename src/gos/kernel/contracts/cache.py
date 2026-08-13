"""Cache contract.

Standard 22: the platform must remain operationally understandable if cache data
disappears. That is a property of the *callers*, so this interface offers no way
to express "store this permanently" — every write takes a TTL, and every read
can miss.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class Cache(Protocol):
    """Key/value cache with expiry. Never a source of truth."""

    async def get(self, key: str) -> bytes | None:
        """The cached value, or ``None`` on a miss."""
        ...

    async def set(self, key: str, value: bytes, *, ttl_seconds: int) -> None:
        """Store `value` for at most `ttl_seconds`."""
        ...

    async def delete(self, key: str) -> None:
        """Evict `key`. Succeeds whether or not it was present."""
        ...

    async def incr(self, key: str, *, ttl_seconds: int) -> int:
        """Atomically increment a counter, returning the new value.

        Used for rate limiting, where the atomicity is the point.
        """
        ...
