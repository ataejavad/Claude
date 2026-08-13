"""End-to-end HTTP tests for messaging's one route.

`test_session_requires_authentication` needs no Synapse — it never reaches
`ProvisionMatrixSession`. The 200 case is a real integration test against a
live homeserver, mirroring `tests/platform/test_migrations.py`'s pattern:

    GOS_TEST_MATRIX_BASE_URL=http://localhost:8008 pytest -m requires_matrix
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient
from tests.conftest import matrix_url

PREFIX = "/api/v1/messaging"
IDENTITY_PREFIX = "/api/v1/identity"

MATRIX_BASE_URL = matrix_url()

skip_without_matrix = pytest.mark.skipif(
    MATRIX_BASE_URL is None, reason="set GOS_TEST_MATRIX_BASE_URL to run this test"
)


async def test_session_requires_authentication(client: AsyncClient) -> None:
    response = await client.post(f"{PREFIX}/session")
    assert response.status_code == 401


@pytest.mark.requires_matrix
@skip_without_matrix
async def test_session_provisions_a_real_matrix_session(client: AsyncClient) -> None:
    sign_up = await client.post(
        f"{IDENTITY_PREFIX}/tenants",
        json={
            "tenant_name": "Acme Inc",
            "tenant_slug": f"acme-{id(client)}",
            "email": "owner@acme.io",
            "password": "correct horse battery",
            "display_name": "Owner",
        },
    )
    assert sign_up.status_code == 201, sign_up.text
    access_token = sign_up.json()["tokens"]["access_token"]

    response = await client.post(
        f"{PREFIX}/session", headers={"Authorization": f"Bearer {access_token}"}
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["user_id"].startswith("@gos_")
    assert body["access_token"]
    assert body["device_id"]
    assert body["homeserver_url"]
