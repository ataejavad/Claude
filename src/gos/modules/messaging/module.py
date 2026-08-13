"""Wires the messaging module's interfaces to their implementations.

Since ADR-0009, this module owns no domain model and no database of its
own — its only responsibility is bridging an authenticated GOS actor into a
Matrix session, so `register()` needs neither `Database` nor `EventBus`."""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import APIRouter

from gos.kernel.config import Environment, Settings
from gos.kernel.errors import ConfigurationError
from gos.kernel.logging import get_logger
from gos.modules.messaging.application.contracts import MatrixAdminClient
from gos.modules.messaging.application.use_cases import ProvisionMatrixSession
from gos.modules.messaging.infrastructure.matrix_admin_client import HttpxMatrixAdminClient
from gos.modules.messaging.infrastructure.settings import MessagingSettings
from gos.modules.messaging.presentation.router import router as messaging_router

if TYPE_CHECKING:
    from gos.kernel.container import Container

logger = get_logger(__name__)


class MessagingModule:
    name = "messaging"
    # Not load-bearing at register()/start() time — the dependency on
    # identity's capabilities (get_current_actor) is resolved lazily,
    # per-request, exactly like every other module that reuses it.
    # Declared anyway because the dependency is real.
    depends_on: tuple[str, ...] = ("identity",)

    def register(self, container: Container) -> None:
        platform_settings = container.resolve(Settings)
        messaging_settings = MessagingSettings()

        if platform_settings.environment is Environment.PRODUCTION and (
            messaging_settings.uses_insecure_default_secret
            or not messaging_settings.admin_access_token.get_secret_value()
        ):
            raise ConfigurationError(
                "GOS_MATRIX__REGISTRATION_SHARED_SECRET and GOS_MATRIX__ADMIN_ACCESS_TOKEN "
                "must be set in production — the defaults would let anyone forge or fail to "
                "provision Matrix sessions."
            )

        admin_client = HttpxMatrixAdminClient(messaging_settings)

        container.register(MessagingSettings, messaging_settings)
        container.register(MatrixAdminClient, admin_client)
        container.register(
            ProvisionMatrixSession, ProvisionMatrixSession(admin_client, messaging_settings)
        )

        if messaging_settings.uses_insecure_default_secret:
            logger.warning(
                "messaging_using_insecure_default_matrix_secret",
                hint="set GOS_MATRIX__REGISTRATION_SHARED_SECRET before deploying",
            )

    async def start(self, container: Container) -> None:
        pass

    async def stop(self, container: Container) -> None:
        admin_client = container.try_resolve(MatrixAdminClient)
        if isinstance(admin_client, HttpxMatrixAdminClient):
            await admin_client.aclose()

    def router(self) -> APIRouter | None:
        return messaging_router
