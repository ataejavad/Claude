"""Fixtures shared by every messaging test below this directory."""

from __future__ import annotations

import pytest

from gos.bootstrap import Platform
from gos.kernel.config import Settings
from gos.kernel.container import Container
from gos.modules.identity.module import IdentityModule
from gos.modules.messaging.application.contracts import MatrixSession
from gos.modules.messaging.infrastructure.settings import MessagingSettings
from gos.modules.messaging.module import MessagingModule


@pytest.fixture
def platform(settings: Settings, container: Container) -> Platform:
    # Messaging's one route needs an authenticated actor, so identity is
    # wired alongside it here — the same real dependency MessagingModule
    # itself declares (`depends_on = ("identity",)`).
    return Platform(
        settings=settings, container=container, modules=[IdentityModule(), MessagingModule()]
    )


@pytest.fixture
def messaging_settings() -> MessagingSettings:
    return MessagingSettings(server_name="gos.test")


class FakeMatrixAdminClient:
    """Satisfies `application.contracts.MatrixAdminClient` — an in-memory
    stand-in for Synapse's admin API, for tests that don't need a real
    homeserver. `application/test_use_cases.py` no longer needs a database
    fixture at all, a genuine simplification ADR-0009 brings."""

    def __init__(self) -> None:
        self.registered: set[str] = set()
        self.login_calls: list[str] = []

    async def register_user(self, *, localpart: str, display_name: str) -> str:
        self.registered.add(localpart)
        return f"@{localpart}:gos.test"

    async def login_as_user(
        self, matrix_user_id: str, *, device_display_name: str
    ) -> MatrixSession:
        self.login_calls.append(matrix_user_id)
        return MatrixSession(
            homeserver_url="http://gos.test",
            user_id=matrix_user_id,
            access_token=f"fake-token-for-{matrix_user_id}",
            device_id="FAKEDEVICE",
        )


@pytest.fixture
def fake_matrix_admin_client() -> FakeMatrixAdminClient:
    return FakeMatrixAdminClient()
