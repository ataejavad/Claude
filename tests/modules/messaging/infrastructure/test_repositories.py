"""Repository round trips, including the parts most likely to silently break:
participant diffing, the direct-conversation lookup, and cursor pagination."""

from __future__ import annotations

from gos.kernel.ids import uuid7
from gos.modules.messaging.domain.conversation import Conversation
from gos.modules.messaging.infrastructure.repositories import (
    SqlAlchemyConversationRepository,
    SqlAlchemyMessageRepository,
)
from gos.platform.db.session import Database


async def test_a_conversation_round_trips_with_its_participants(database: Database) -> None:
    tenant_id, a, b = uuid7(), uuid7(), uuid7()
    conversation = Conversation.start_direct(tenant_id=tenant_id, user_a=a, user_b=b)

    async with database.session_scope() as session:
        await SqlAlchemyConversationRepository(session).add(conversation)
        await session.commit()

    async with database.session_scope() as session:
        loaded = await SqlAlchemyConversationRepository(session).get(conversation.id)

    assert loaded is not None
    assert loaded.participant_ids == frozenset({a, b})
    assert loaded.kind == conversation.kind


async def test_find_direct_locates_an_existing_conversation_either_order(
    database: Database,
) -> None:
    tenant_id, a, b = uuid7(), uuid7(), uuid7()
    conversation = Conversation.start_direct(tenant_id=tenant_id, user_a=a, user_b=b)

    async with database.session_scope() as session:
        await SqlAlchemyConversationRepository(session).add(conversation)
        await session.commit()

    async with database.session_scope() as session:
        repo = SqlAlchemyConversationRepository(session)
        forward = await repo.find_direct(tenant_id, a, b)
        reverse = await repo.find_direct(tenant_id, b, a)

    assert forward is not None
    assert reverse is not None
    assert forward.id == reverse.id == conversation.id


async def test_find_direct_does_not_match_a_group_with_the_same_members(
    database: Database,
) -> None:
    tenant_id, a, b = uuid7(), uuid7(), uuid7()
    group = Conversation.start_group(
        tenant_id=tenant_id, created_by=a, title="Not a DM", participant_ids=frozenset({b})
    )

    async with database.session_scope() as session:
        await SqlAlchemyConversationRepository(session).add(group)
        await session.commit()

    async with database.session_scope() as session:
        found = await SqlAlchemyConversationRepository(session).find_direct(tenant_id, a, b)

    assert found is None


async def test_list_for_participant_only_returns_conversations_they_are_in(
    database: Database,
) -> None:
    tenant_id, a, b, c = uuid7(), uuid7(), uuid7(), uuid7()
    with_a = Conversation.start_direct(tenant_id=tenant_id, user_a=a, user_b=b)
    without_a = Conversation.start_direct(tenant_id=tenant_id, user_a=b, user_b=c)

    async with database.session_scope() as session:
        repo = SqlAlchemyConversationRepository(session)
        await repo.add(with_a)
        await repo.add(without_a)
        await session.commit()

    async with database.session_scope() as session:
        result = await SqlAlchemyConversationRepository(session).list_for_participant(tenant_id, a)

    assert [c.id for c in result] == [with_a.id]


async def test_participant_removal_is_persisted(database: Database) -> None:
    tenant_id, creator, member = uuid7(), uuid7(), uuid7()
    group = Conversation.start_group(
        tenant_id=tenant_id, created_by=creator, title="Team", participant_ids=frozenset({member})
    )

    async with database.session_scope() as session:
        await SqlAlchemyConversationRepository(session).add(group)
        await session.commit()

    group.remove_participant(member)
    async with database.session_scope() as session:
        await SqlAlchemyConversationRepository(session).add(group)
        await session.commit()

    async with database.session_scope() as session:
        loaded = await SqlAlchemyConversationRepository(session).get(group.id)

    assert loaded is not None
    assert member not in loaded.participant_ids
    assert creator in loaded.participant_ids


async def test_messages_paginate_newest_first_with_a_stable_cursor(database: Database) -> None:
    tenant_id, a, b = uuid7(), uuid7(), uuid7()
    conversation = Conversation.start_direct(tenant_id=tenant_id, user_a=a, user_b=b)

    async with database.session_scope() as session:
        await SqlAlchemyConversationRepository(session).add(conversation)
        await session.commit()

    sent = []
    async with database.session_scope() as session:
        messages = SqlAlchemyMessageRepository(session)
        for text in ["first", "second", "third"]:
            message = conversation.post_message(sender_id=a, body=text)
            await messages.add(message)
            sent.append(message)
        await session.commit()

    async with database.session_scope() as session:
        page = await SqlAlchemyMessageRepository(session).list_for_conversation(
            conversation.id, before_id=None, limit=2
        )
    assert [m.body for m in page] == ["third", "second"]

    async with database.session_scope() as session:
        next_page = await SqlAlchemyMessageRepository(session).list_for_conversation(
            conversation.id, before_id=page[-1].id, limit=2
        )
    assert [m.body for m in next_page] == ["first"]
