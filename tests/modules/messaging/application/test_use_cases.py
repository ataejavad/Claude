"""ProvisionMatrixSession exercised against a fake Synapse admin client.

Unlike identity's use-case tests, this needs no database fixture at all —
messaging owns no data of its own since ADR-0009 (Standard 36: business
logic carries strong unit coverage and does not need a database to prove
it)."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest
from tests.modules.messaging.conftest import FakeMatrixAdminClient

from gos.modules.messaging.application.use_cases import ProvisionMatrixSession
from gos.modules.messaging.domain.errors import MatrixProvisioningError
from gos.modules.messaging.domain.matrix_identity import matrix_localpart_for, matrix_user_id_for
from gos.modules.messaging.infrastructure.settings import MessagingSettings


@pytest.fixture
def provision(
    fake_matrix_admin_client: FakeMatrixAdminClient, messaging_settings: MessagingSettings
) -> ProvisionMatrixSession:
    return ProvisionMatrixSession(fake_matrix_admin_client, messaging_settings)


async def test_provisions_and_logs_in(
    provision: ProvisionMatrixSession,
    fake_matrix_admin_client: FakeMatrixAdminClient,
    messaging_settings: MessagingSettings,
) -> None:
    user_id = uuid4()

    session = await provision.execute(user_id=user_id, display_name="Ada")

    expected_matrix_id = matrix_user_id_for(user_id, messaging_settings.server_name)
    assert session.user_id == expected_matrix_id
    assert session.access_token == f"fake-token-for-{expected_matrix_id}"
    assert matrix_localpart_for(user_id) in fake_matrix_admin_client.registered
    assert fake_matrix_admin_client.login_calls == [expected_matrix_id]


async def test_wraps_unexpected_failures_from_the_admin_client(
    provision: ProvisionMatrixSession, fake_matrix_admin_client: FakeMatrixAdminClient
) -> None:
    async def boom(*args: Any, **kwargs: Any) -> str:
        raise RuntimeError("network exploded")

    fake_matrix_admin_client.register_user = boom  # type: ignore[method-assign]

    with pytest.raises(MatrixProvisioningError):
        await provision.execute(user_id=uuid4(), display_name="Ada")
