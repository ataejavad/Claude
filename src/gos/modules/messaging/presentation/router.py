"""HTTP and WebSocket routes for messaging.

Authentication reuses identity's `get_current_actor` — the same dependency
every module needing "a real caller" imports, rather than each module
re-verifying tokens itself. No `requires(permission)` here: as the module
docstring explains, authorization in this module is membership-based, decided
by the `Conversation` aggregate, not by a granted RBAC permission.

The WebSocket connection is receive-only for clients on purpose. Accepting
commands over the socket would mean a second, parallel path for validation,
auth and permission checks that duplicates the REST one; instead, every write
goes through the REST endpoints below (audited, validated, and covered by the
same error handling as the rest of the API), and the socket exists purely to
push what those endpoints already committed.
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, WebSocket, WebSocketDisconnect, status

from gos.kernel.context import Actor, require_context
from gos.kernel.errors import AuthenticationError
from gos.modules.identity.application.contracts import TokenService
from gos.modules.identity.domain.errors import InvalidTokenError
from gos.modules.identity.presentation.dependencies import get_current_actor
from gos.modules.messaging.application.use_cases import (
    AddParticipant,
    ListConversations,
    ListMessages,
    RemoveParticipant,
    SendMessage,
    StartDirectConversation,
    StartGroupConversation,
)
from gos.modules.messaging.domain.conversation import Conversation
from gos.modules.messaging.domain.message import Message
from gos.modules.messaging.infrastructure.realtime import ConnectionManager
from gos.modules.messaging.presentation.schemas import (
    AddParticipantRequest,
    ConversationResponse,
    MessageResponse,
    SendMessageRequest,
    StartDirectConversationRequest,
    StartGroupConversationRequest,
)

router = APIRouter(prefix="/messaging", tags=["messaging"])


def _conversation_response(conversation: Conversation) -> ConversationResponse:
    return ConversationResponse(
        id=conversation.id,
        tenant_id=conversation.tenant_id,
        kind=conversation.kind.value,
        title=conversation.title,
        created_by=conversation.created_by,
        participant_ids=sorted(conversation.participant_ids),
    )


def _message_response(message: Message) -> MessageResponse:
    return MessageResponse(
        id=message.id,
        conversation_id=message.conversation_id,
        sender_id=message.sender_id,
        body=message.body,
    )


def _require_tenant() -> UUID:
    ctx = require_context()
    if ctx.tenant_id is None:
        raise AuthenticationError("No tenant is bound to this request.")
    return ctx.tenant_id


@router.get(
    "/conversations", response_model=list[ConversationResponse], summary="List my conversations"
)
async def list_conversations(
    request: Request, actor: Actor = Depends(get_current_actor)
) -> list[ConversationResponse]:
    use_case: ListConversations = request.app.state.container.resolve(ListConversations)
    conversations = await use_case.execute(tenant_id=_require_tenant(), user_id=UUID(actor.id))
    return [_conversation_response(c) for c in conversations]


@router.post(
    "/conversations/direct",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Start (or resume) a direct conversation",
)
async def start_direct_conversation(
    body: StartDirectConversationRequest,
    request: Request,
    actor: Actor = Depends(get_current_actor),
) -> ConversationResponse:
    use_case: StartDirectConversation = request.app.state.container.resolve(StartDirectConversation)
    conversation = await use_case.execute(
        tenant_id=_require_tenant(), user_a=UUID(actor.id), user_b=body.user_id
    )
    return _conversation_response(conversation)


@router.post(
    "/conversations/group",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Start a group conversation",
)
async def start_group_conversation(
    body: StartGroupConversationRequest,
    request: Request,
    actor: Actor = Depends(get_current_actor),
) -> ConversationResponse:
    use_case: StartGroupConversation = request.app.state.container.resolve(StartGroupConversation)
    conversation = await use_case.execute(
        tenant_id=_require_tenant(),
        created_by=UUID(actor.id),
        title=body.title,
        participant_ids=frozenset(body.participant_ids),
    )
    return _conversation_response(conversation)


@router.post(
    "/conversations/{conversation_id}/participants",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Add a participant to a group",
)
async def add_participant(
    conversation_id: UUID,
    body: AddParticipantRequest,
    request: Request,
    actor: Actor = Depends(get_current_actor),
) -> None:
    use_case: AddParticipant = request.app.state.container.resolve(AddParticipant)
    await use_case.execute(
        tenant_id=_require_tenant(),
        conversation_id=conversation_id,
        actor_id=UUID(actor.id),
        user_id=body.user_id,
    )


@router.delete(
    "/conversations/{conversation_id}/participants/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a participant from a group",
)
async def remove_participant(
    conversation_id: UUID,
    user_id: UUID,
    request: Request,
    actor: Actor = Depends(get_current_actor),
) -> None:
    use_case: RemoveParticipant = request.app.state.container.resolve(RemoveParticipant)
    await use_case.execute(
        tenant_id=_require_tenant(),
        conversation_id=conversation_id,
        actor_id=UUID(actor.id),
        user_id=user_id,
    )


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Send a message",
)
async def send_message(
    conversation_id: UUID,
    body: SendMessageRequest,
    request: Request,
    actor: Actor = Depends(get_current_actor),
) -> MessageResponse:
    use_case: SendMessage = request.app.state.container.resolve(SendMessage)
    message = await use_case.execute(
        tenant_id=_require_tenant(),
        conversation_id=conversation_id,
        sender_id=UUID(actor.id),
        body=body.body,
    )
    return _message_response(message)


@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=list[MessageResponse],
    summary="Message history, newest first",
)
async def list_messages(
    conversation_id: UUID,
    request: Request,
    actor: Actor = Depends(get_current_actor),
    before_id: UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
) -> list[MessageResponse]:
    use_case: ListMessages = request.app.state.container.resolve(ListMessages)
    messages = await use_case.execute(
        tenant_id=_require_tenant(),
        conversation_id=conversation_id,
        actor_id=UUID(actor.id),
        before_id=before_id,
        limit=limit,
    )
    return [_message_response(m) for m in messages]


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, token: str = Query(...)) -> None:
    """Real-time push. Authenticated by an access token passed as a query
    parameter — browsers cannot set custom headers on a WebSocket handshake,
    which is the usual reason this pattern is used instead of a bearer
    header. The token is short-lived (ADR-0007), which is what keeps a token
    leaking into a server access log an acceptable risk here."""
    token_service: TokenService = websocket.app.state.container.resolve(TokenService)

    try:
        claims = token_service.verify_access_token(token)
    except InvalidTokenError:
        await websocket.close(code=4401)
        return

    connections: ConnectionManager = websocket.app.state.container.resolve(ConnectionManager)

    await websocket.accept()
    connections.connect(claims.user_id, websocket)
    try:
        while True:
            # The client sends nothing meaningful; this only waits for the
            # disconnect. A ping/keepalive frame from a client library lands
            # here and is discarded.
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        connections.disconnect(claims.user_id, websocket)
