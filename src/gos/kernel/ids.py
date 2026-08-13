"""Identifier generation.

The platform uses UUIDv7 for every persisted identifier. Unlike UUIDv4 it is
time-ordered, so primary-key inserts stay sequential and B-tree indexes do not
fragment — which matters because effectively every table in a multi-tenant
platform is insert-heavy and range-scanned by time.

Python 3.11 has no `uuid.uuid7`, so the layout from RFC 9562 §5.7 is built here:

    | 48 bits unix_ts_ms | 4 bits version | 12 bits rand_a |
    | 2 bits variant | 62 bits rand_b |

`rand_a` holds a monotonic counter rather than pure randomness (RFC 9562 §6.2,
"Replace Leftmost Random Bits with Increased Clock Precision" — method 3). The
timestamp only advances every millisecond, so without it two ids minted in the
same millisecond would order randomly against each other, and "time-ordered"
would hold only at millisecond granularity. With it, every id from this process
is strictly greater than the one before, which is what makes an id usable as a
tiebreaker in a paginated ordering.
"""

from __future__ import annotations

import secrets
import threading
import time
from uuid import UUID

_COUNTER_BITS = 12
_COUNTER_MAX = (1 << _COUNTER_BITS) - 1
_COUNTER_SEED_BITS = 10
"""The counter is seeded from the low bits only, leaving room to increment
~3000 times within one millisecond before it has to roll into the next."""

_lock = threading.Lock()
_last_timestamp_ms = 0
_counter = 0


def uuid7() -> UUID:
    """Generate a time-ordered UUIDv7, strictly increasing within this process."""
    global _last_timestamp_ms, _counter

    with _lock:
        now_ms = time.time_ns() // 1_000_000

        if now_ms > _last_timestamp_ms:
            _last_timestamp_ms = now_ms
            _counter = secrets.randbits(_COUNTER_SEED_BITS)
        elif _counter >= _COUNTER_MAX:
            # More than ~3000 ids in one millisecond, or the wall clock stepped
            # backwards. Borrow from the next millisecond rather than emit a
            # duplicate or an out-of-order id; real time catches up immediately.
            _last_timestamp_ms += 1
            _counter = secrets.randbits(_COUNTER_SEED_BITS)
        else:
            _counter += 1

        timestamp_ms = _last_timestamp_ms
        counter = _counter

    value = (timestamp_ms & 0xFFFFFFFFFFFF) << 80
    value |= 0x7 << 76  # version 7
    value |= counter << 64  # rand_a: monotonic counter
    value |= 0b10 << 62  # RFC 9562 variant
    value |= secrets.randbits(62)  # rand_b

    return UUID(int=value)


def new_id() -> str:
    """A fresh identifier as a string, for request and correlation ids."""
    return str(uuid7())


def timestamp_ms_of(value: UUID) -> int:
    """Extract the embedded millisecond timestamp from a UUIDv7."""
    if value.version != 7:
        raise ValueError(f"expected a UUIDv7, got version {value.version}")
    return value.int >> 80
