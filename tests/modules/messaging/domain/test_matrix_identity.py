"""Pure unit tests — no framework, no I/O."""

from __future__ import annotations

from uuid import UUID

from gos.modules.messaging.domain.matrix_identity import matrix_localpart_for, matrix_user_id_for

SOME_USER_ID = UUID("019ffc7a-9791-71cb-a738-e4d6f08d7f2f")
OTHER_USER_ID = UUID("019ffc7a-ac2e-73ed-8f8e-39274fe3e570")


def test_localpart_is_deterministic_and_derived_from_the_uuid() -> None:
    assert matrix_localpart_for(SOME_USER_ID) == f"gos_{SOME_USER_ID.hex}"
    assert matrix_localpart_for(SOME_USER_ID) == matrix_localpart_for(SOME_USER_ID)


def test_localpart_differs_for_different_users() -> None:
    assert matrix_localpart_for(SOME_USER_ID) != matrix_localpart_for(OTHER_USER_ID)


def test_user_id_combines_localpart_and_server_name() -> None:
    assert matrix_user_id_for(SOME_USER_ID, "gos.local") == f"@gos_{SOME_USER_ID.hex}:gos.local"
