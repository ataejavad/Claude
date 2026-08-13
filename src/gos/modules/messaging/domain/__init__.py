"""Business rules for conversations and messages. No HTTP, no SQL, no WebSocket."""

from gos.modules.messaging.domain.conversation import Conversation, ConversationKind
from gos.modules.messaging.domain.errors import (
    CannotManageDirectConversationError,
    ConversationNotFoundError,
    EmptyMessageError,
    InvalidGroupMembershipError,
    NotAParticipantError,
)
from gos.modules.messaging.domain.message import Message

__all__ = [
    "CannotManageDirectConversationError",
    "Conversation",
    "ConversationKind",
    "ConversationNotFoundError",
    "EmptyMessageError",
    "InvalidGroupMembershipError",
    "Message",
    "NotAParticipantError",
]
