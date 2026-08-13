"""Use cases: coordination of domain objects, transactions and events.

No SQLAlchemy, no JWT library, no HTTP — this layer depends on the
`PasswordHasher` and `TokenService` interfaces declared in `contracts.py`, not
on argon2 or PyJWT (Standard 6).
"""
