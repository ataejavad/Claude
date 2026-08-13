"""Interfaces the application layer needs, implemented by infrastructure.

Kept local to this module rather than promoted to `kernel/contracts/`: nothing
outside identity needs password hashing or JWT issuance, and a kernel contract
used by exactly one module is indirection with no payoff.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, runtime_checkable
from uuid import UUID


@runtime_checkable
class PasswordHasher(Protocol):
    """One-way password hashing. The domain never sees a plaintext password."""

    def hash(self, password: str) -> str: ...

    def verify(self, password: str, password_hash: str) -> bool:
        """Whether `password` matches `password_hash`. Never raises on mismatch."""
        ...


@dataclass(frozen=True, slots=True)
class AccessTokenClaims:
    """What a verified access token asserts about its bearer."""

    user_id: UUID
    tenant_id: UUID
    permissions: frozenset[str]
    display_name: str


@dataclass(frozen=True, slots=True)
class TokenPair:
    access_token: str
    access_token_expires_at: datetime
    refresh_token: str
    refresh_token_expires_at: datetime


@runtime_checkable
class TokenService(Protocol):
    """Issues and verifies the access token. Refresh tokens are opaque and
    stored by `RefreshTokenRepository`, not handled here."""

    def issue_access_token(
        self,
        *,
        user_id: UUID,
        tenant_id: UUID,
        permissions: frozenset[str],
        display_name: str,
    ) -> tuple[str, datetime]:
        """The signed access token and its expiry."""
        ...

    def verify_access_token(self, token: str) -> AccessTokenClaims:
        """Decode and verify `token`. Raises `InvalidTokenError` if it does not
        parse, is expired, or fails signature verification."""
        ...


@dataclass(frozen=True, slots=True)
class RefreshTokenRecord:
    token_id: UUID
    user_id: UUID
    tenant_id: UUID
    expires_at: datetime


@runtime_checkable
class RefreshTokenStore(Protocol):
    """Opaque, revocable refresh tokens.

    Unlike the access token, a refresh token is not self-verifying — it is
    looked up, which is what makes `revoke()` actually take effect immediately
    instead of waiting out a signature's expiry. Only its hash is ever stored,
    so a leaked database backup does not hand out live sessions.
    """

    async def issue(self, *, user_id: UUID, tenant_id: UUID) -> tuple[str, RefreshTokenRecord]:
        """A fresh raw token and its record. The raw value is returned once."""
        ...

    async def verify(self, raw_token: str) -> RefreshTokenRecord:
        """The record for `raw_token`. Raises `InvalidTokenError` if it does not
        exist, is expired, or was revoked."""
        ...

    async def revoke(self, token_id: UUID) -> None: ...
