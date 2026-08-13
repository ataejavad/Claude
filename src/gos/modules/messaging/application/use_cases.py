"""Use cases: one class per operation, same shape as every other module's."""

from __future__ import annotations

from uuid import UUID

from gos.kernel.logging import get_logger
from gos.modules.messaging.application.contracts import MatrixAdminClient, MatrixSession
from gos.modules.messaging.domain.errors import MatrixProvisioningError
from gos.modules.messaging.domain.matrix_identity import matrix_localpart_for, matrix_user_id_for
from gos.modules.messaging.infrastructure.settings import MessagingSettings

logger = get_logger(__name__)


class ProvisionMatrixSession:
    """Bridges an already-authenticated GOS actor into a Matrix session:
    ensure their shadow Matrix account exists, then mint a fresh access
    token for it. Called on every `POST /messaging/session` — lazily, not
    at GOS signup/login, so a Synapse outage never breaks core identity
    flows (Standard 32)."""

    def __init__(self, admin_client: MatrixAdminClient, settings: MessagingSettings) -> None:
        self._admin_client = admin_client
        self._settings = settings

    async def execute(self, *, user_id: UUID, display_name: str) -> MatrixSession:
        matrix_user_id = matrix_user_id_for(user_id, self._settings.server_name)
        try:
            await self._admin_client.register_user(
                localpart=matrix_localpart_for(user_id), display_name=display_name
            )
            return await self._admin_client.login_as_user(
                matrix_user_id, device_display_name="GOS Console"
            )
        except MatrixProvisioningError:
            raise
        except Exception as exc:
            logger.error("matrix_session_provisioning_failed", user_id=str(user_id), exc_info=exc)
            raise MatrixProvisioningError(
                "Could not provision a messaging session right now.", cause=exc
            ) from exc
