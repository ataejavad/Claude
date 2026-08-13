"""HTTP routes for messaging. One route: bridge an authenticated GOS actor
into a Matrix session. Everything else — rooms, timelines, sending
messages, typing, presence, voice/video calls — happens directly between
the frontend (`matrix-js-sdk`) and Synapse, with no further GOS backend
involvement (ADR-0009)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Request

from gos.kernel.context import Actor
from gos.modules.identity.presentation.dependencies import get_current_actor
from gos.modules.messaging.application.contracts import MatrixSession
from gos.modules.messaging.application.use_cases import ProvisionMatrixSession
from gos.modules.messaging.presentation.schemas import MatrixSessionResponse

router = APIRouter(prefix="/messaging", tags=["messaging"])


def _session_response(session: MatrixSession) -> MatrixSessionResponse:
    return MatrixSessionResponse(
        homeserver_url=session.homeserver_url,
        user_id=session.user_id,
        access_token=session.access_token,
        device_id=session.device_id,
    )


@router.post(
    "/session",
    response_model=MatrixSessionResponse,
    summary="Provision or refresh the caller's Matrix session",
)
async def create_matrix_session(
    request: Request, actor: Actor = Depends(get_current_actor)
) -> MatrixSessionResponse:
    use_case: ProvisionMatrixSession = request.app.state.container.resolve(ProvisionMatrixSession)
    session = await use_case.execute(
        user_id=UUID(actor.id), display_name=actor.display_name or ""
    )
    return _session_response(session)
