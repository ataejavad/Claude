"""Synapse's admin API, the platform's one adapter to it (Standard 3: every
external system reached through an adapter, no vendor specifics anywhere
else in the codebase).

Two calls, both documented Synapse admin endpoints:

* Shared-secret registration (`GET`/`POST /_synapse/admin/v1/register`) —
  HMAC-signed with `registration_shared_secret`, the same mechanism
  `infra/matrix/bootstrap-admin.sh` uses once to create the server-admin
  account this client authenticates as for the second call. A 400
  `M_USER_IN_USE` response means the account already exists, which is a
  legitimate outcome here, not a failure — provisioning has no state of its
  own to check first, so idempotency comes from Synapse's own response.
* "Login as user" (`POST /_synapse/admin/v1/users/<id>/login`) — mints an
  access token for another account without needing their password, which is
  the whole point: GOS is the real identity provider, Matrix is not.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from collections.abc import Awaitable, Callable

import httpx

from gos.kernel.logging import get_logger
from gos.modules.messaging.application.contracts import MatrixSession
from gos.modules.messaging.domain.errors import MatrixProvisioningError
from gos.modules.messaging.infrastructure.settings import MessagingSettings

logger = get_logger(__name__)

_REGISTER_PATH = "/_synapse/admin/v1/register"
_MAX_ATTEMPTS = 2


class HttpxMatrixAdminClient:
    """Satisfies `application.contracts.MatrixAdminClient`."""

    def __init__(self, settings: MessagingSettings) -> None:
        self._settings = settings
        self._client = httpx.AsyncClient(
            base_url=settings.admin_base_url,
            timeout=httpx.Timeout(
                connect=settings.connect_timeout_seconds,
                read=settings.read_timeout_seconds,
                write=settings.read_timeout_seconds,
                pool=settings.connect_timeout_seconds,
            ),
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def register_user(self, *, localpart: str, display_name: str) -> str:
        password = secrets.token_urlsafe(32)  # discarded immediately — never stored, never reused
        secret = self._settings.registration_shared_secret.get_secret_value()

        async def attempt() -> httpx.Response:
            nonce_response = await self._client.get(_REGISTER_PATH)
            nonce_response.raise_for_status()
            nonce = nonce_response.json()["nonce"]

            mac = hmac.new(
                secret.encode(),
                "\x00".join((nonce, localpart, password, "notadmin")).encode(),
                hashlib.sha1,
            ).hexdigest()

            return await self._client.post(
                _REGISTER_PATH,
                json={
                    "nonce": nonce,
                    "username": localpart,
                    "password": password,
                    "admin": False,
                    "mac": mac,
                },
            )

        response = await _with_retries(attempt, action="matrix_register_user")

        if response.status_code == httpx.codes.OK:
            return str(response.json()["user_id"])
        if response.status_code == httpx.codes.BAD_REQUEST and response.json().get(
            "errcode"
        ) == "M_USER_IN_USE":
            return f"@{localpart}:{self._settings.server_name}"

        logger.error(
            "matrix_register_user_failed",
            status_code=response.status_code,
            body=response.text,
        )
        raise MatrixProvisioningError("Could not provision a messaging session right now.")

    async def login_as_user(
        self, matrix_user_id: str, *, device_display_name: str
    ) -> MatrixSession:
        admin_token = self._settings.admin_access_token.get_secret_value()
        if not admin_token:
            raise MatrixProvisioningError("Messaging is not fully configured yet.")

        async def attempt() -> httpx.Response:
            return await self._client.post(
                f"/_synapse/admin/v1/users/{matrix_user_id}/login",
                headers={"Authorization": f"Bearer {admin_token}"},
            )

        response = await _with_retries(attempt, action="matrix_login_as_user")
        if response.status_code != httpx.codes.OK:
            logger.error(
                "matrix_login_as_user_failed",
                status_code=response.status_code,
                body=response.text,
            )
            raise MatrixProvisioningError("Could not provision a messaging session right now.")

        access_token = str(response.json()["access_token"])

        # Verified against a real Synapse instance: the admin "login as
        # user" API mints a token with no device bound to it at all — the
        # response has no device_id, and a subsequent whoami with that token
        # doesn't report one either (confirmed manually and via
        # infrastructure/test_matrix_admin_client.py). matrix-js-sdk still
        # wants a deviceId to tag its own outgoing traffic with, so one is
        # generated here rather than assumed from a Synapse response that
        # doesn't exist. It labels this device locally; it does not need to
        # match anything server-side for the messaging/calling features this
        # module supports today (no cross-signing/E2EE key management).
        device_id = secrets.token_hex(5).upper()

        return MatrixSession(
            homeserver_url=self._settings.public_base_url,
            user_id=matrix_user_id,
            access_token=access_token,
            device_id=device_id,
        )


async def _with_retries(
    make_request: Callable[[], Awaitable[httpx.Response]], *, action: str
) -> httpx.Response:
    """A small retry around transient network/5xx failures only (Standard
    31) — never blindly retried on the register path's business outcomes
    (M_USER_IN_USE is success, not a failure), since a retry there would
    require a fresh nonce anyway and the caller handles that per-attempt."""
    last_error: Exception | None = None
    for attempt_number in range(1, _MAX_ATTEMPTS + 1):
        try:
            response = await make_request()
            if response.status_code < 500:
                return response
            last_error = MatrixProvisioningError(f"Synapse returned {response.status_code}.")
        except httpx.TransportError as exc:
            last_error = exc

        logger.warning(
            "matrix_admin_request_retrying",
            action=action,
            attempt=attempt_number,
            error=str(last_error),
        )

    assert last_error is not None
    if isinstance(last_error, MatrixProvisioningError):
        raise last_error
    raise MatrixProvisioningError("Could not reach the messaging service.", cause=last_error)
