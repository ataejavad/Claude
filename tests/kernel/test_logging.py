from __future__ import annotations

from gos.kernel.context import Actor, RequestContext, use_context
from gos.kernel.ids import uuid7
from gos.kernel.logging import REDACTED, bind_request_context, redact_sensitive


class TestRedaction:
    def test_credential_shaped_keys_are_redacted(self) -> None:
        event = redact_sensitive(
            None,
            "info",
            {
                "event": "login",
                "password": "hunter2",
                "api_key": "sk-live-123",
                "access_token": "abc",
                "authorization": "Bearer xyz",
            },
        )

        assert event["password"] == REDACTED
        assert event["api_key"] == REDACTED
        assert event["access_token"] == REDACTED
        assert event["authorization"] == REDACTED

    def test_ordinary_fields_survive(self) -> None:
        event = redact_sensitive(None, "info", {"event": "login", "user_id": "u1"})

        assert event["user_id"] == "u1"

    def test_nested_credentials_are_redacted(self) -> None:
        event = redact_sensitive(None, "info", {"config": {"host": "db", "password": "hunter2"}})

        assert event["config"] == {"host": "db", "password": REDACTED}

    def test_matching_is_case_insensitive_and_partial(self) -> None:
        event = redact_sensitive(None, "info", {"DB_PASSWORD": "x", "userToken": "y"})

        assert event["DB_PASSWORD"] == REDACTED
        assert event["userToken"] == REDACTED


class TestContextBinding:
    def test_records_carry_the_ambient_context(self) -> None:
        tenant_id = uuid7()
        context = RequestContext(
            request_id="req-1",
            correlation_id="corr-1",
            actor=Actor(id="user-1", kind="agent"),
            tenant_id=tenant_id,
        )

        with use_context(context):
            event = bind_request_context(None, "info", {"event": "something"})

        assert event["request_id"] == "req-1"
        assert event["correlation_id"] == "corr-1"
        assert event["actor_id"] == "user-1"
        assert event["actor_kind"] == "agent"
        assert event["tenant_id"] == str(tenant_id)

    def test_records_outside_a_request_are_left_alone(self) -> None:
        event = bind_request_context(None, "info", {"event": "startup"})

        assert "request_id" not in event

    def test_explicit_values_are_not_overwritten(self) -> None:
        context = RequestContext(
            request_id="req-1", correlation_id="corr-1", actor=Actor(id="user-1")
        )

        with use_context(context):
            event = bind_request_context(None, "info", {"actor_id": "explicit"})

        assert event["actor_id"] == "explicit"
