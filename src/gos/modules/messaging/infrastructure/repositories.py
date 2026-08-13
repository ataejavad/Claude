"""SQLAlchemy implementations of the messaging domain's repository interfaces.

Cursor pagination in `list_for_conversation` uses the message id directly
rather than `created_at`: UUIDv7 ids are strictly time-ordered within this
process (`kernel.ids.uuid7`), so `id < before_id` already means "sent before
that message," with no tie-breaking needed and one less column to sort by.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from gos.modules.messaging.domain.conversation import Conversation, ConversationKind
from gos.modules.messaging.domain.message import Message
from gos.modules.messaging.infrastructure.models import (
    ConversationParticipantRecord,
    ConversationRecord,
    MessageRecord,
)


class SqlAlchemyConversationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, conversation_id: UUID) -> Conversation | None:
        record = await self._session.get(ConversationRecord, conversation_id)
        if record is None:
            return None
        return await self._hydrate(record)

    async def find_direct(self, tenant_id: UUID, user_a: UUID, user_b: UUID) -> Conversation | None:
        participants = ConversationParticipantRecord
        # Two independent correlated EXISTS subqueries against the same
        # table — not a self-join, so no alias is needed: each `exists()`
        # call is its own subquery, correlated to the outer conversation by
        # `conversation_id`, and the two never appear in the same FROM list.
        stmt = select(ConversationRecord).where(
            ConversationRecord.tenant_id == tenant_id,
            ConversationRecord.kind == ConversationKind.DIRECT.value,
            exists().where(
                participants.conversation_id == ConversationRecord.id,
                participants.user_id == user_a,
            ),
            exists().where(
                participants.conversation_id == ConversationRecord.id,
                participants.user_id == user_b,
            ),
        )
        result = await self._session.execute(stmt)
        record = result.scalars().first()
        return await self._hydrate(record) if record is not None else None

    async def list_for_participant(self, tenant_id: UUID, user_id: UUID) -> list[Conversation]:
        stmt = (
            select(ConversationRecord)
            .where(
                ConversationRecord.tenant_id == tenant_id,
                exists().where(
                    ConversationParticipantRecord.conversation_id == ConversationRecord.id,
                    ConversationParticipantRecord.user_id == user_id,
                ),
            )
            .order_by(ConversationRecord.created_at.desc())
        )
        result = await self._session.execute(stmt)
        records = result.scalars().all()
        return [await self._hydrate(record) for record in records]

    async def add(self, conversation: Conversation) -> None:
        record = await self._session.get(ConversationRecord, conversation.id)
        if record is None:
            record = ConversationRecord(id=conversation.id, tenant_id=conversation.tenant_id)
            self._session.add(record)
        record.kind = conversation.kind.value
        record.title = conversation.title
        record.created_by = conversation.created_by

        # No ORM relationship() links ConversationRecord to its participant
        # rows (same reasoning as identity's Tenant/Role/User), so this row
        # must exist before a participant referencing it is written.
        await self._session.flush()

        result = await self._session.execute(
            select(ConversationParticipantRecord.user_id).where(
                ConversationParticipantRecord.conversation_id == conversation.id
            )
        )
        existing = set(result.scalars().all())

        for user_id in conversation.participant_ids - existing:
            self._session.add(
                ConversationParticipantRecord(
                    conversation_id=conversation.id,
                    user_id=user_id,
                    tenant_id=conversation.tenant_id,
                )
            )

        removed = existing - conversation.participant_ids
        if removed:
            for user_id in removed:
                participant = await self._session.get(
                    ConversationParticipantRecord, (conversation.id, user_id)
                )
                if participant is not None:
                    await self._session.delete(participant)

    async def _hydrate(self, record: ConversationRecord) -> Conversation:
        result = await self._session.execute(
            select(ConversationParticipantRecord.user_id).where(
                ConversationParticipantRecord.conversation_id == record.id
            )
        )
        participant_ids = frozenset(result.scalars().all())
        return Conversation(
            id=record.id,
            tenant_id=record.tenant_id,
            kind=ConversationKind(record.kind),
            title=record.title,
            created_by=record.created_by,
            participant_ids=participant_ids,
        )


class SqlAlchemyMessageRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, message: Message) -> None:
        self._session.add(
            MessageRecord(
                id=message.id,
                tenant_id=message.tenant_id,
                conversation_id=message.conversation_id,
                sender_id=message.sender_id,
                body=message.body,
            )
        )

    async def list_for_conversation(
        self, conversation_id: UUID, *, before_id: UUID | None, limit: int
    ) -> list[Message]:
        stmt = (
            select(MessageRecord)
            .where(MessageRecord.conversation_id == conversation_id)
            .order_by(MessageRecord.id.desc())
            .limit(limit)
        )
        if before_id is not None:
            stmt = stmt.where(MessageRecord.id < before_id)

        result = await self._session.execute(stmt)
        return [
            Message(
                id=record.id,
                tenant_id=record.tenant_id,
                conversation_id=record.conversation_id,
                sender_id=record.sender_id,
                body=record.body,
            )
            for record in result.scalars().all()
        ]
