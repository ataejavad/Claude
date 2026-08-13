"""Messaging-specific errors, subclassing the kernel's taxonomy.

`ConversationNotFoundError` deliberately covers two different situations — a
conversation that does not exist, and one that exists but the caller is not a
participant of. Standard 29's non-disclosure principle, applied the same way
the identity module applies it to logins: a caller who is not a participant
should not be able to distinguish "wrong id" from "not your conversation" by
watching for a 404 versus a 403.
"""

from __future__ import annotations

from gos.kernel.errors import DomainRuleError, NotFoundError


class ConversationNotFoundError(NotFoundError):
    code = "conversation_not_found"


class NotAParticipantError(DomainRuleError):
    """Defense in depth inside the aggregate itself.

    The use case is expected to have already turned "not a participant" into
    a `ConversationNotFoundError` before ever calling
    `Conversation.post_message` — this exists so the invariant holds even if
    a future caller reaches the aggregate some other way.
    """

    code = "not_a_participant"


class EmptyMessageError(DomainRuleError):
    code = "empty_message"


class InvalidGroupMembershipError(DomainRuleError):
    code = "invalid_group_membership"


class CannotManageDirectConversationError(DomainRuleError):
    """Direct conversations have fixed, immutable membership — the two
    participants are set at creation and there is no operation that changes
    them, unlike a group's."""

    code = "cannot_manage_direct_conversation"
