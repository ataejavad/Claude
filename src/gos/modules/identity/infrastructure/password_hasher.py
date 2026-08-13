"""Password hashing via argon2id.

Argon2id (the `argon2-cffi` default) rather than bcrypt: it is the PHC winner,
memory-hard against GPU/ASIC cracking, and has no bcrypt's 72-byte silent
truncation to reason about.
"""

from __future__ import annotations

from argon2 import PasswordHasher as _Argon2PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError


class Argon2PasswordHasher:
    """Satisfies `application.contracts.PasswordHasher`."""

    def __init__(self) -> None:
        self._impl = _Argon2PasswordHasher()

    def hash(self, password: str) -> str:
        return self._impl.hash(password)

    def verify(self, password: str, password_hash: str) -> bool:
        try:
            self._impl.verify(password_hash, password)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False
        return True
