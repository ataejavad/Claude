"""Object storage contract.

Standard 43: business code depends on `ObjectStorage`, so S3, Azure Blob, GCS or
a local directory are deployment choices rather than rewrites.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class StoredObject:
    """Metadata about a stored blob."""

    key: str
    size_bytes: int
    content_type: str
    created_at: datetime
    etag: str | None = None


@runtime_checkable
class ObjectStorage(Protocol):
    """Blob storage addressed by key."""

    async def put(
        self,
        key: str,
        data: bytes,
        *,
        content_type: str = "application/octet-stream",
    ) -> StoredObject: ...

    async def get(self, key: str) -> bytes:
        """The object's bytes. Raises `NotFoundError` if absent."""
        ...

    async def stream(self, key: str) -> AsyncIterator[bytes]:
        """The object as a byte stream, for payloads too large to hold in memory."""
        ...

    async def delete(self, key: str) -> None: ...

    async def exists(self, key: str) -> bool: ...
