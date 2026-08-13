"""Use cases exercised against real infrastructure (SQLite)."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from gos.kernel.ids import uuid7
from gos.modules.messaging.application.unit_of_work import MessagingUnitOfWork
from gos.modules.messaging.application.use_cases import (
    AddParticipant,
    ListConversations,
    ListMessages,
    RemoveParticipant,
    SendMessage,
    StartDirectConversation,
    StartGroupConversation,
)
from gos.modules.messaging.domain.errors import ConversationNotFoundError, EmptyMessageError

UowFactory = Callable[[], MessagingUnitOfWork]


@pytest.fixture
def start_direct(messaging_uow_factory: UowFactory) -> StartDirectConversation:
    return StartDirectConversation(messaging_uow_factory)


@pytest.fixture
def start_group(messaging_uow_factory: UowFactory) -> StartGroupConversation:
    return StartGroupConversation(messaging_uow_factory)


@pytest.fixture
def send_message(messaging_uow_factory: UowFactory) -> SendMessage:
    return SendMessage(messaging_uow_factory)


@pytest.fixture
def list_messages(messaging_uow_factory: UowFactory) -> ListMessages:
    return ListMessages(messaging_uow_factory)


@pytest.fixture
def list_conversations(messaging_uow_factory: UowFactory) -> ListConversations:
    return ListConversations(messaging_uow_factory)


class TestStartDirectConversation:
    async def test_creates_a_conversation_between_two_users(
        self, start_direct: StartDirectConversation
    ) -> None:
        tenant_id, a, b = uuid7(), uuid7(), uuid7()

        conversation = await start_direct.execute(tenant_id=tenant_id, user_a=a, user_b=b)

        assert conversation.participant_ids == frozenset({a, b})

    async def test_starting_the_same_dm_twice_returns_the_same_conversation(
        self, start_direct: StartDirectConversation
    ) -> None:
        tenant_id, a, b = uuid7(), uuid7(), uuid7()

        first = await start_direct.execute(tenant_id=tenant_id, user_a=a, user_b=b)
        second = await start_direct.execute(tenant_id=tenant_id, user_a=b, user_b=a)

        assert first.id == second.id


class TestSendMessage:
    async def test_a_participant_can_send(
        self, start_direct: StartDirectConversation, send_message: SendMessage
    ) -> None:
        tenant_id, a, b = uuid7(), uuid7(), uuid7()
        conversation = await start_direct.execute(tenant_id=tenant_id, user_a=a, user_b=b)

        message = await send_message.execute(
            tenant_id=tenant_id, conversation_id=conversation.id, sender_id=a, body="hi"
        )

        assert message.body == "hi"

    async def test_a_non_participant_gets_not_found_not_forbidden(
        self, start_direct: StartDirectConversation, send_message: SendMessage
    ) -> None:
        """Standard 29 applied to conversations the same way identity applies
        it to logins: existence is not confirmed to a non-member."""
        tenant_id, a, b = uuid7(), uuid7(), uuid7()
        conversation = await start_direct.execute(tenant_id=tenant_id, user_a=a, user_b=b)

        with pytest.raises(ConversationNotFoundError):
            await send_message.execute(
                tenant_id=tenant_id,
                conversation_id=conversation.id,
                sender_id=uuid7(),
                body="I shouldn't be here",
            )

    async def test_a_different_tenants_conversation_is_not_found(
        self, start_direct: StartDirectConversation, send_message: SendMessage
    ) -> None:
        a, b = uuid7(), uuid7()
        conversation = await start_direct.execute(tenant_id=uuid7(), user_a=a, user_b=b)

        with pytest.raises(ConversationNotFoundError):
            await send_message.execute(
                tenant_id=uuid7(),  # a different tenant
                conversation_id=conversation.id,
                sender_id=a,
                body="cross-tenant",
            )

    async def test_an_unknown_conversation_is_not_found(self, send_message: SendMessage) -> None:
        with pytest.raises(ConversationNotFoundError):
            await send_message.execute(
                tenant_id=uuid7(), conversation_id=uuid7(), sender_id=uuid7(), body="hi"
            )

    async def test_an_empty_body_is_rejected(
        self, start_direct: StartDirectConversation, send_message: SendMessage
    ) -> None:
        tenant_id, a, b = uuid7(), uuid7(), uuid7()
        conversation = await start_direct.execute(tenant_id=tenant_id, user_a=a, user_b=b)

        with pytest.raises(EmptyMessageError):
            await send_message.execute(
                tenant_id=tenant_id, conversation_id=conversation.id, sender_id=a, body="   "
            )


class TestListMessages:
    async def test_returns_messages_newest_first(
        self,
        start_direct: StartDirectConversation,
        send_message: SendMessage,
        list_messages: ListMessages,
    ) -> None:
        tenant_id, a, b = uuid7(), uuid7(), uuid7()
        conversation = await start_direct.execute(tenant_id=tenant_id, user_a=a, user_b=b)
        for text in ["first", "second"]:
            await send_message.execute(
                tenant_id=tenant_id, conversation_id=conversation.id, sender_id=a, body=text
            )

        messages = await list_messages.execute(
            tenant_id=tenant_id,
            conversation_id=conversation.id,
            actor_id=b,
            before_id=None,
            limit=10,
        )

        assert [m.body for m in messages] == ["second", "first"]

    async def test_a_non_participant_cannot_read_history(
        self,
        start_direct: StartDirectConversation,
        send_message: SendMessage,
        list_messages: ListMessages,
    ) -> None:
        tenant_id, a, b = uuid7(), uuid7(), uuid7()
        conversation = await start_direct.execute(tenant_id=tenant_id, user_a=a, user_b=b)
        await send_message.execute(
            tenant_id=tenant_id, conversation_id=conversation.id, sender_id=a, body="secret"
        )

        with pytest.raises(ConversationNotFoundError):
            await list_messages.execute(
                tenant_id=tenant_id,
                conversation_id=conversation.id,
                actor_id=uuid7(),
                before_id=None,
                limit=10,
            )


class TestGroupMembershipUseCases:
    @pytest.fixture
    def add_participant(self, messaging_uow_factory: UowFactory) -> AddParticipant:
        return AddParticipant(messaging_uow_factory)

    @pytest.fixture
    def remove_participant(self, messaging_uow_factory: UowFactory) -> RemoveParticipant:
        return RemoveParticipant(messaging_uow_factory)

    async def test_a_member_can_add_someone_else(
        self,
        start_group: StartGroupConversation,
        add_participant: AddParticipant,
        list_conversations: ListConversations,
    ) -> None:
        tenant_id, creator, newcomer = uuid7(), uuid7(), uuid7()
        conversation = await start_group.execute(
            tenant_id=tenant_id, created_by=creator, title="Team", participant_ids=frozenset()
        )

        await add_participant.execute(
            tenant_id=tenant_id,
            conversation_id=conversation.id,
            actor_id=creator,
            user_id=newcomer,
        )

        newcomers_conversations = await list_conversations.execute(
            tenant_id=tenant_id, user_id=newcomer
        )
        assert [c.id for c in newcomers_conversations] == [conversation.id]

    async def test_a_non_member_cannot_add_anyone(
        self, start_group: StartGroupConversation, add_participant: AddParticipant
    ) -> None:
        tenant_id, creator = uuid7(), uuid7()
        conversation = await start_group.execute(
            tenant_id=tenant_id, created_by=creator, title="Team", participant_ids=frozenset()
        )

        with pytest.raises(ConversationNotFoundError):
            await add_participant.execute(
                tenant_id=tenant_id,
                conversation_id=conversation.id,
                actor_id=uuid7(),
                user_id=uuid7(),
            )

    async def test_removal_takes_a_conversation_out_of_the_removed_users_list(
        self,
        start_group: StartGroupConversation,
        add_participant: AddParticipant,
        remove_participant: RemoveParticipant,
        list_conversations: ListConversations,
    ) -> None:
        tenant_id, creator, member = uuid7(), uuid7(), uuid7()
        conversation = await start_group.execute(
            tenant_id=tenant_id, created_by=creator, title="Team", participant_ids=frozenset()
        )
        await add_participant.execute(
            tenant_id=tenant_id, conversation_id=conversation.id, actor_id=creator, user_id=member
        )

        await remove_participant.execute(
            tenant_id=tenant_id, conversation_id=conversation.id, actor_id=creator, user_id=member
        )

        assert await list_conversations.execute(tenant_id=tenant_id, user_id=member) == []
