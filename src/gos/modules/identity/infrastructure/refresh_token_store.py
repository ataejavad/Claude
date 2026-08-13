"""Refresh tokens as hashed, revocable database rows.

The raw token is a high-entropy random string, returned to the caller exactly
once at issue time. Only its SHA-256 digest is ever persisted — the same
reasoning as a password hash, except reversible verification isn't needed
here: a refresh token is compared by recomputing the digest and matching it
against the stored one, so nothing that could reconstruct a live session
survives in a database dump (Standard 28).
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select

from gos.kernel.ids import uuid7
from gos.modules.identity.application.contracts import RefreshTokenRecord
from gos.modules.identity.domain.errors import InvalidTokenError
from gos.modules.identity.infrastructure.models import RefreshTokenRecord as RefreshTokenRow
from gos.modules.identity.infrastructure.settings import IdentitySettings
from gos.platform.db.session import Database

_TOKEN_BYTES = 32


def _hash(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _as_utc(value: datetime) -> datetime:
    """Normalise a loaded timestamp to a UTC-aware `datetime`.

    PostgreSQL round-trips `DateTime(timezone=True)` as timezone-aware.
    SQLite — used by the test suite — has no native timestamp-with-timezone
    type and hands the same column back naive. Every value this module writes
    is already UTC, so a naive value is simply stamped with that tzinfo rather
    than reinterpreted.
    """
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


class SqlAlchemyRefreshTokenStore:
    """Satisfies `application.contracts.RefreshTokenStore`."""

    def __init__(self, database: Database, settings: IdentitySettings) -> None:
        self._database = database
        self._settings = settings

    async def issue(self, *, user_id: UUID, tenant_id: UUID) -> tuple[str, RefreshTokenRecord]:
        raw_token = secrets.token_urlsafe(_TOKEN_BYTES)
        token_id = uuid7()
        expires_at = datetime.now(UTC) + timedelta(seconds=self._settings.refresh_token_ttl_seconds)

        async with self._database.session_scope() as session:
            session.add(
                RefreshTokenRow(
                    id=token_id,
                    token_hash=_hash(raw_token),
                    user_id=user_id,
                    tenant_id=tenant_id,
                    expires_at=expires_at,
                )
            )
            await session.commit()

        return raw_token, RefreshTokenRecord(
            token_id=token_id, user_id=user_id, tenant_id=tenant_id, expires_at=expires_at
        )

    async def verify(self, raw_token: str) -> RefreshTokenRecord:
        async with self._database.session_scope() as session:
            result = await session.execute(
                select(RefreshTokenRow).where(RefreshTokenRow.token_hash == _hash(raw_token))
            )
            row = result.scalar_one_or_none()

        if row is None or row.revoked_at is not None or _as_utc(row.expires_at) < datetime.now(UTC):
            raise InvalidTokenError("The refresh token is invalid, expired, or revoked.")

        return RefreshTokenRecord(
            token_id=row.id,
            user_id=row.user_id,
            tenant_id=row.tenant_id,
            expires_at=_as_utc(row.expires_at),
        )

    async def revoke(self, token_id: UUID) -> None:
        async with self._database.session_scope() as session:
            row = await session.get(RefreshTokenRow, token_id)
            if row is not None and row.revoked_at is None:
                row.revoked_at = datetime.now(UTC)
                await session.commit()
