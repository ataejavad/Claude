"""HttpxMatrixAdminClient exercised against a real Synapse homeserver.

Skipped unless one is reachable — mirrors `tests/platform/test_migrations.py`:

    GOS_TEST_MATRIX_BASE_URL=http://localhost:8008 pytest -m requires_matrix
"""

from __future__ import annotations

from uuid import uuid4

import httpx
import pytest
from tests.conftest import matrix_url

from gos.modules.messaging.infrastructure.matrix_admin_client import HttpxMatrixAdminClient
from gos.modules.messaging.infrastructure.settings import MessagingSettings

pytestmark = pytest.mark.requires_matrix

MATRIX_BASE_URL = matrix_url()

skip_without_matrix = pytest.mark.skipif(
    MATRIX_BASE_URL is None,
    reason="set GOS_TEST_MATRIX_BASE_URL to run the Matrix admin client tests",
)


@pytest.fixture
def live_messaging_settings() -> MessagingSettings:
    assert MATRIX_BASE_URL is not None
    # registration_shared_secret and admin_access_token come from .env —
    # the same real values infra/matrix/bootstrap-admin.sh produced.
    return MessagingSettings(admin_base_url=MATRIX_BASE_URL)


@skip_without_matrix
async def test_register_then_login_then_whoami(live_messaging_settings: MessagingSettings) -> None:
    client = HttpxMatrixAdminClient(live_messaging_settings)
    try:
        localpart = f"gos_test_{uuid4().hex}"

        matrix_user_id = await client.register_user(localpart=localpart, display_name="Test User")
        assert matrix_user_id == f"@{localpart}:{live_messaging_settings.server_name}"

        # Registering the same localpart twice is idempotent — Synapse's
        # M_USER_IN_USE is treated as success, not an error.
        again = await client.register_user(localpart=localpart, display_name="Test User")
        assert again == matrix_user_id

        session = await client.login_as_user(matrix_user_id, device_display_name="pytest")
        assert session.user_id == matrix_user_id
        assert session.access_token
        assert session.device_id

        async with httpx.AsyncClient(base_url=live_messaging_settings.public_base_url) as http:
            whoami = await http.get(
                "/_matrix/client/v3/account/whoami",
                headers={"Authorization": f"Bearer {session.access_token}"},
            )
        assert whoami.status_code == 200
        assert whoami.json()["user_id"] == matrix_user_id
    finally:
        await client.aclose()
