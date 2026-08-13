"""Access tokens as signed, stateless JWTs.

Permissions are embedded in the token at issue time rather than looked up on
every request. The trade this makes explicit: a permission change (a role
edited, a role revoked) takes effect on that user's *next* login or refresh,
not immediately — acceptable given the access token's short TTL (15 minutes by
default), and far cheaper than a database round trip on every authenticated
request. A revoked *refresh* token, by contrast, takes effect immediately,
because `RefreshTokenStore.verify` is a lookup rather than a signature check.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt

from gos.modules.identity.application.contracts import AccessTokenClaims
from gos.modules.identity.domain.errors import InvalidTokenError
from gos.modules.identity.infrastructure.settings import IdentitySettings

_ISSUER = "gos-platform-identity"


class JwtTokenService:
    """Satisfies `application.contracts.TokenService`."""

    def __init__(self, settings: IdentitySettings) -> None:
        self._settings = settings

    def issue_access_token(
        self,
        *,
        user_id: UUID,
        tenant_id: UUID,
        permissions: frozenset[str],
        display_name: str,
    ) -> tuple[str, datetime]:
        now = datetime.now(UTC)
        expires_at = now + timedelta(seconds=self._settings.access_token_ttl_seconds)

        claims = {
            "iss": _ISSUER,
            "sub": str(user_id),
            "tenant_id": str(tenant_id),
            "permissions": sorted(permissions),
            "display_name": display_name,
            "iat": now,
            "exp": expires_at,
        }
        token = jwt.encode(
            claims,
            self._settings.jwt_secret.get_secret_value(),
            algorithm=self._settings.jwt_algorithm,
        )
        return token, expires_at

    def verify_access_token(self, token: str) -> AccessTokenClaims:
        try:
            claims = jwt.decode(
                token,
                self._settings.jwt_secret.get_secret_value(),
                algorithms=[self._settings.jwt_algorithm],
                issuer=_ISSUER,
                options={"require": ["exp", "iat", "sub", "tenant_id"]},
            )
        except jwt.PyJWTError as exc:
            raise InvalidTokenError("The access token is invalid or has expired.") from exc

        try:
            return AccessTokenClaims(
                user_id=UUID(claims["sub"]),
                tenant_id=UUID(claims["tenant_id"]),
                permissions=frozenset(claims.get("permissions", [])),
                display_name=claims.get("display_name", ""),
            )
        except (KeyError, ValueError) as exc:
            raise InvalidTokenError("The access token's claims are malformed.") from exc
