from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from uuid import UUID, uuid4

import pytest

from gos.kernel.domain.entity import AggregateRoot, Entity, ValueObject
from gos.kernel.ids import timestamp_ms_of, uuid7


@dataclass(eq=False)
class User(Entity):
    email: str = ""


@dataclass(eq=False)
class Order(Entity):
    email: str = ""


@dataclass(frozen=True)
class Money(ValueObject):
    amount: int
    currency: str


class TestEntityIdentity:
    def test_identity_survives_attribute_changes(self) -> None:
        """A user who changed their email is still the same user."""
        user = User(email="old@example.com")
        same_user = User(id=user.id, email="new@example.com")

        assert user == same_user

    def test_different_ids_are_different_entities(self) -> None:
        assert User(email="a@example.com") != User(email="a@example.com")

    def test_types_are_not_conflated(self) -> None:
        """Sharing an id does not make a User an Order."""
        shared_id = uuid7()
        assert User(id=shared_id) != Order(id=shared_id)

    def test_entities_are_hashable_by_identity(self) -> None:
        user = User(email="a@example.com")
        assert {user, User(id=user.id, email="b@example.com")} == {user}

    def test_comparison_with_a_non_entity_is_not_an_error(self) -> None:
        assert User() != "not an entity"


class TestValueObject:
    def test_values_are_compared_by_attributes(self) -> None:
        assert Money(10, "USD") == Money(10, "USD")
        assert Money(10, "USD") != Money(10, "EUR")


class TestAggregateRoot:
    def test_a_fresh_aggregate_has_no_events(self) -> None:
        assert not AggregateRoot().has_pending_events

    def test_each_aggregate_has_its_own_event_list(self) -> None:
        """A mutable default shared across instances would be a real bug here."""
        first, second = AggregateRoot(), AggregateRoot()
        first._pending_events.append(object())  # type: ignore[arg-type]

        assert not second.has_pending_events


class TestIdentifiers:
    def test_ids_are_uuid7(self) -> None:
        assert uuid7().version == 7

    def test_ids_are_strictly_increasing(self) -> None:
        """Sequential ids keep index inserts sequential.

        A thousand ids are minted far faster than the millisecond clock ticks,
        so this only holds because of the monotonic counter in `rand_a`.
        """
        ids = [uuid7() for _ in range(1000)]

        assert ids == sorted(ids)

    def test_ids_carry_their_creation_time(self) -> None:
        before = int(time.time() * 1000)
        value = uuid7()
        after = int(time.time() * 1000)

        assert before <= timestamp_ms_of(value) <= after + 1

    def test_ids_are_unique(self) -> None:
        assert len({uuid7() for _ in range(1000)}) == 1000

    def test_ids_are_unique_across_threads(self) -> None:
        """The counter is shared process-wide, so it has to be thread-safe."""
        ids: list[UUID] = []
        lock = threading.Lock()

        def mint() -> None:
            batch = [uuid7() for _ in range(200)]
            with lock:
                ids.extend(batch)

        threads = [threading.Thread(target=mint) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert len(set(ids)) == len(ids) == 1600

    def test_the_timestamp_of_a_non_v7_uuid_is_refused(self) -> None:
        with pytest.raises(ValueError, match="version 4"):
            timestamp_ms_of(uuid4())
