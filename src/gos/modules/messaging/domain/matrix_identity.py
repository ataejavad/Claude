"""How a GOS user is addressed in Matrix.

A pure mapping, not a lookup table: the Matrix localpart is derived directly
from the GOS user's UUID rather than their email or display name, so it is
never guessable from anything GOS shows a user in another tenant (ADR-0009,
"What we accept" — Synapse itself has no concept of GOS's tenants, so this
mapping is the only thing standing between a leaked user id and an unwanted
room invite).
"""

from __future__ import annotations

from uuid import UUID


def matrix_localpart_for(user_id: UUID) -> str:
    return f"gos_{user_id.hex}"


def matrix_user_id_for(user_id: UUID, server_name: str) -> str:
    return f"@{matrix_localpart_for(user_id)}:{server_name}"
