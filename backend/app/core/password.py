"""Password hashing helpers (Argon2id — 镇岳 MUST)."""

from __future__ import annotations

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

# Library defaults are Argon2id with modern OWASP-aligned parameters.
_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    """Return Argon2id encoded hash. Never log the result."""
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Constant-time verify. Returns False on any mismatch or malformed hash."""
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


# Dummy hash for timing equalization when email is unknown (镇岳 SHOULD).
_DUMMY_HASH: str | None = None


def _dummy_hash() -> str:
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = hash_password("__la_dummy_password_for_timing__")
    return _DUMMY_HASH


def verify_password_or_dummy(*, password_hash: str | None, password: str) -> bool:
    """Verify against real hash, or run a dummy verify when user is missing."""
    if password_hash is None:
        verify_password(_dummy_hash(), password)
        return False
    return verify_password(password_hash, password)
