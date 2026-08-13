from __future__ import annotations

import pytest

from gos.kernel.ids import uuid7
from gos.modules.messaging.domain.conversation import Conversation, ConversationKind
from gos.modules.messaging.domain.errors import (
    CannotManageDirectConversationError,
    EmptyMessageError,
    InvalidGroupMembershipError,
    NotAParticipantError,
)
from gos.modules.messaging.domain.events import (
    DirectConversationStarted,
    GroupConversationCreated,
    MessageSent,
    ParticipantAdded,
    ParticipantRemoved,
)


class TestStartDirect:
    def test_has_exactly_the_two_participants(self) -> None:
        a, b = uuid7(), uuid7()
        conversation = Conversation.start_direct(tenant_id=uuid7(), user_a=a, user_b=b)

        assert conversation.participant_ids == frozenset({a, b})
        assert conversation.kind is ConversationKind.DIRECT
        assert conversation.is_direct

    def test_records_a_started_event(self) -> None:
        a, b = uuid7(), uuid7()
        conversation = Conversation.start_direct(tenant_id=uuid7(), user_a=a, user_b=b)

        event = conversation.pull_events()[0]
        assert isinstance(event, DirectConversationStarted)
        assert set(event.participant_ids) == {a, b}

    def test_rejects_starting_a_conversation_with_oneself(self) -> None:
        user = uuid7()
        with pytest.raises(InvalidGroupMembershipError):
            Conversation.start_direct(tenant_id=uuid7(), user_a=user, user_b=user)


class TestStartGroup:
    def test_the_creator_is_always_a_participant(self) -> None:
        creator, other = uuid7(), uuid7()
        conversation = Conversation.start_group(
            tenant_id=uuid7(), created_by=creator, title="Team", participant_ids=frozenset({other})
        )

        assert creator in conversation.participant_ids
        assert other in conversation.participant_ids
        assert not conversation.is_direct

    def test_a_creator_named_twice_is_not_duplicated(self) -> None:
        creator = uuid7()
        conversation = Conversation.start_group(
            tenant_id=uuid7(),
            created_by=creator,
            title="Team",
            participant_ids=frozenset({creator}),
        )
        assert conversation.participant_ids == frozenset({creator})

    def test_records_a_created_event(self) -> None:
        creator = uuid7()
        conversation = Conversation.start_group(
            tenant_id=uuid7(), created_by=creator, title="Team", participant_ids=frozenset()
        )
        event = conversation.pull_events()[0]
        assert isinstance(event, GroupConversationCreated)
        assert event.title == "Team"

    def test_rejects_an_empty_title(self) -> None:
        with pytest.raises(InvalidGroupMembershipError):
            Conversation.start_group(
                tenant_id=uuid7(), created_by=uuid7(), title="   ", participant_ids=frozenset()
            )


class TestGroupMembership:
    def _group(self) -> Conversation:
        return Conversation.start_group(
            tenant_id=uuid7(), created_by=uuid7(), title="Team", participant_ids=frozenset()
        )

    def test_adding_a_participant_records_an_event(self) -> None:
        group = self._group()
        group.pull_events()
        newcomer = uuid7()

        group.add_participant(newcomer)

        assert newcomer in group.participant_ids
        assert isinstance(group.pull_events()[0], ParticipantAdded)

    def test_adding_the_same_participant_twice_is_a_no_op(self) -> None:
        group = self._group()
        newcomer = uuid7()
        group.add_participant(newcomer)
        group.pull_events()

        group.add_participant(newcomer)

        assert group.pull_events() == []

    def test_removing_a_participant_records_an_event(self) -> None:
        group = self._group()
        member = uuid7()
        group.add_participant(member)
        group.pull_events()

        group.remove_participant(member)

        assert member not in group.participant_ids
        assert isinstance(group.pull_events()[0], ParticipantRemoved)

    def test_removing_someone_not_present_is_a_no_op(self) -> None:
        group = self._group()
        group.pull_events()

        group.remove_participant(uuid7())

        assert group.pull_events() == []

    def test_direct_conversations_refuse_membership_changes(self) -> None:
        direct = Conversation.start_direct(tenant_id=uuid7(), user_a=uuid7(), user_b=uuid7())

        with pytest.raises(CannotManageDirectConversationError):
            direct.add_participant(uuid7())

        with pytest.raises(CannotManageDirectConversationError):
            direct.remove_participant(next(iter(direct.participant_ids)))


class TestPostMessage:
    def test_a_participant_can_post(self) -> None:
        a, b = uuid7(), uuid7()
        conversation = Conversation.start_direct(tenant_id=uuid7(), user_a=a, user_b=b)
        conversation.pull_events()

        message = conversation.post_message(sender_id=a, body="hello")

        assert message.body == "hello"
        assert message.sender_id == a
        assert message.conversation_id == conversation.id

    def test_records_message_sent_with_every_other_participant_as_recipient(self) -> None:
        a, b, c = uuid7(), uuid7(), uuid7()
        conversation = Conversation.start_group(
            tenant_id=uuid7(), created_by=a, title="Team", participant_ids=frozenset({b, c})
        )
        conversation.pull_events()

        conversation.post_message(sender_id=a, body="hello team")

        event = conversation.pull_events()[0]
        assert isinstance(event, MessageSent)
        assert set(event.recipient_ids) == {b, c}
        assert a not in event.recipient_ids

    def test_a_non_participant_cannot_post(self) -> None:
        conversation = Conversation.start_direct(tenant_id=uuid7(), user_a=uuid7(), user_b=uuid7())

        with pytest.raises(NotAParticipantError):
            conversation.post_message(sender_id=uuid7(), body="I shouldn't be here")

    def test_an_empty_message_is_rejected(self) -> None:
        a, b = uuid7(), uuid7()
        conversation = Conversation.start_direct(tenant_id=uuid7(), user_a=a, user_b=b)

        with pytest.raises(EmptyMessageError):
            conversation.post_message(sender_id=a, body="   ")

    def test_message_body_is_trimmed(self) -> None:
        a, b = uuid7(), uuid7()
        conversation = Conversation.start_direct(tenant_id=uuid7(), user_a=a, user_b=b)

        message = conversation.post_message(sender_id=a, body="  hi  ")

        assert message.body == "hi"

    def test_an_overly_long_message_is_rejected(self) -> None:
        a, b = uuid7(), uuid7()
        conversation = Conversation.start_direct(tenant_id=uuid7(), user_a=a, user_b=b)

        with pytest.raises(EmptyMessageError):
            conversation.post_message(sender_id=a, body="x" * 8_001)
