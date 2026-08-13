"""The Message aggregate.

A message is its own aggregate rather than a list living inside `Conversation`
— a conversation with thousands of messages must not require loading all of
them just to check who its participants are, or to post one more. The two are
linked only by `conversation_id`.

`Message` has no `create()`/factory of its own and raises no events: it is
always constructed by `Conversation.post_message`, which is the aggregate that
owns the "only participants may post" invariant and therefore the one that
records `MessageSent`.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from gos.kernel.domain.entity import Entity


@dataclass(eq=False, kw_only=True)
class Message(Entity):
    tenant_id: UUID
    conversation_id: UUID
    sender_id: UUID
    body: str = ""
