"""Short-lived email codes and password-reset secrets (Redis or memory)."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import threading
import time
from dataclasses import dataclass

from app.core.logging import get_logger
from app.core.session import SessionStoreUnavailableError

logger = get_logger("learningagent.credentials")

EMAIL_CODE_TTL_SECONDS = 600
RESET_TTL_SECONDS = 1800
_DUMMY_HASH = hashlib.sha256(b"learningagent-credential-dummy").hexdigest()


def hash_secret(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def secrets_match(stored_hash: str | None, presented: str) -> bool:
    candidate = hash_secret(presented)
    if not stored_hash:
        hmac.compare_digest(_DUMMY_HASH, candidate)
        return False
    return hmac.compare_digest(stored_hash, candidate)


def new_email_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def new_reset_token() -> str:
    return secrets.token_urlsafe(32)


@dataclass
class _MemoryItem:
    digest: str
    expires_at: float
    user_id: str | None = None


class CredentialStoreUnavailableError(SessionStoreUnavailableError):
    """Redis is required and cannot store a short-lived credential."""


class MemoryCredentialStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._codes: dict[str, _MemoryItem] = {}
        self._resets_by_user: dict[str, str] = {}
        self._resets_by_hash: dict[str, _MemoryItem] = {}

    def put_email_code(self, *, scene: str, email: str, code: str, ttl: int) -> None:
        key = _code_key(scene, email)
        with self._lock:
            self._codes[key] = _MemoryItem(
                digest=hash_secret(code),
                expires_at=time.time() + ttl,
            )

    def take_email_code(self, *, scene: str, email: str, code: str) -> bool:
        """Return True and delete on match. Wrong or expired codes stay until TTL."""
        key = _code_key(scene, email)
        with self._lock:
            item = self._codes.get(key)
            if item is None or item.expires_at <= time.time():
                self._codes.pop(key, None)
                secrets_match(None, code)
                return False
            if not secrets_match(item.digest, code):
                return False
            self._codes.pop(key, None)
            return True

    def put_reset(self, *, user_id: str, token: str, ttl: int) -> None:
        digest = hash_secret(token)
        with self._lock:
            previous = self._resets_by_user.get(user_id)
            if previous:
                self._resets_by_hash.pop(previous, None)
            self._resets_by_user[user_id] = digest
            self._resets_by_hash[digest] = _MemoryItem(
                digest=digest,
                expires_at=time.time() + ttl,
                user_id=user_id,
            )

    def preview_reset(self, token: str) -> str | None:
        return self._lookup_reset(token, consume=False)

    def take_reset(self, token: str) -> str | None:
        return self._lookup_reset(token, consume=True)

    def _lookup_reset(self, token: str, *, consume: bool) -> str | None:
        digest = hash_secret(token)
        with self._lock:
            item = self._resets_by_hash.get(digest)
            if item is None or item.expires_at <= time.time() or not item.user_id:
                self._resets_by_hash.pop(digest, None)
                secrets_match(None, token)
                return None
            current = self._resets_by_user.get(item.user_id)
            if current != digest:
                return None
            if consume:
                self._resets_by_hash.pop(digest, None)
                self._resets_by_user.pop(item.user_id, None)
            return item.user_id

    def clear(self) -> None:
        with self._lock:
            self._codes.clear()
            self._resets_by_user.clear()
            self._resets_by_hash.clear()


class RedisCredentialStore:
    def __init__(self, redis_url: str) -> None:
        import redis

        client: redis.Redis = redis.Redis.from_url(
            redis_url,
            decode_responses=True,
            socket_connect_timeout=2.0,
            socket_timeout=2.0,
        )
        self._client = client
        self._client.ping()

    def put_email_code(self, *, scene: str, email: str, code: str, ttl: int) -> None:
        try:
            self._client.setex(
                _code_key(scene, email),
                ttl,
                json.dumps({"digest": hash_secret(code)}),
            )
        except Exception as exc:
            raise CredentialStoreUnavailableError(
                f"redis put code failed: {type(exc).__name__}"
            ) from exc

    def take_email_code(self, *, scene: str, email: str, code: str) -> bool:
        key = _code_key(scene, email)
        try:
            raw = self._client.get(key)
        except Exception as exc:
            raise CredentialStoreUnavailableError(
                f"redis get code failed: {type(exc).__name__}"
            ) from exc
        digest = _digest_from(raw)
        if digest is None or not secrets_match(digest, code):
            secrets_match(digest, code)
            return False
        try:
            self._client.delete(key)
        except Exception as exc:
            raise CredentialStoreUnavailableError(
                f"redis delete code failed: {type(exc).__name__}"
            ) from exc
        return True

    def put_reset(self, *, user_id: str, token: str, ttl: int) -> None:
        digest = hash_secret(token)
        user_key = _reset_user_key(user_id)
        try:
            previous = self._client.get(user_key)
            pipe = self._client.pipeline()
            if isinstance(previous, str) and previous:
                pipe.delete(_reset_token_key(previous))
            pipe.setex(user_key, ttl, digest)
            pipe.setex(
                _reset_token_key(digest),
                ttl,
                json.dumps({"user_id": user_id}),
            )
            pipe.execute()
        except Exception as exc:
            raise CredentialStoreUnavailableError(
                f"redis put reset failed: {type(exc).__name__}"
            ) from exc

    def preview_reset(self, token: str) -> str | None:
        return self._lookup_reset(token, consume=False)

    def take_reset(self, token: str) -> str | None:
        return self._lookup_reset(token, consume=True)

    def _lookup_reset(self, token: str, *, consume: bool) -> str | None:
        digest = hash_secret(token)
        token_key = _reset_token_key(digest)
        try:
            raw = self._client.get(token_key)
        except Exception as exc:
            raise CredentialStoreUnavailableError(
                f"redis get reset failed: {type(exc).__name__}"
            ) from exc
        user_id = _user_from(raw)
        if user_id is None:
            secrets_match(None, token)
            return None
        try:
            current = self._client.get(_reset_user_key(user_id))
        except Exception as exc:
            raise CredentialStoreUnavailableError(
                f"redis get reset user failed: {type(exc).__name__}"
            ) from exc
        if current != digest:
            return None
        if consume:
            try:
                pipe = self._client.pipeline()
                pipe.delete(token_key)
                pipe.delete(_reset_user_key(user_id))
                pipe.execute()
            except Exception as exc:
                raise CredentialStoreUnavailableError(
                    f"redis delete reset failed: {type(exc).__name__}"
                ) from exc
        return user_id


class UnavailableCredentialStore:
    def put_email_code(self, *, scene: str, email: str, code: str, ttl: int) -> None:
        _ = (scene, email, code, ttl)
        raise CredentialStoreUnavailableError("credential store unavailable")

    def take_email_code(self, *, scene: str, email: str, code: str) -> bool:
        _ = (scene, email, code)
        raise CredentialStoreUnavailableError("credential store unavailable")

    def put_reset(self, *, user_id: str, token: str, ttl: int) -> None:
        _ = (user_id, token, ttl)
        raise CredentialStoreUnavailableError("credential store unavailable")

    def preview_reset(self, token: str) -> str | None:
        _ = token
        raise CredentialStoreUnavailableError("credential store unavailable")

    def take_reset(self, token: str) -> str | None:
        _ = token
        raise CredentialStoreUnavailableError("credential store unavailable")


def _code_key(scene: str, email: str) -> str:
    return f"la:email_code:{scene}:{email}"


def _reset_user_key(user_id: str) -> str:
    return f"la:pwdreset:user:{user_id}"


def _reset_token_key(digest: str) -> str:
    return f"la:pwdreset:token:{digest}"


def _digest_from(raw: object) -> str | None:
    if not isinstance(raw, str):
        return None
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(parsed, dict):
        return None
    digest = parsed.get("digest")
    return digest if isinstance(digest, str) and digest else None


def _user_from(raw: object) -> str | None:
    if not isinstance(raw, str):
        return None
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(parsed, dict):
        return None
    user_id = parsed.get("user_id")
    return user_id if isinstance(user_id, str) and user_id else None


_store: MemoryCredentialStore | RedisCredentialStore | UnavailableCredentialStore | None = None


def get_credential_store() -> (
    MemoryCredentialStore | RedisCredentialStore | UnavailableCredentialStore
):
    global _store
    if _store is None:
        _store = MemoryCredentialStore()
    return _store


def init_credential_store(*, redis_url: str | None, persistence_strict: bool) -> None:
    global _store
    if redis_url:
        try:
            _store = RedisCredentialStore(redis_url)
            logger.info("credential_store_ready", extra={"backend": "redis"})
            return
        except Exception as exc:
            if persistence_strict:
                _store = UnavailableCredentialStore()
                logger.warning(
                    "credential_store_unavailable",
                    extra={"err_type": type(exc).__name__},
                )
                return
    _store = MemoryCredentialStore()
    logger.info("credential_store_ready", extra={"backend": "memory"})


def reset_credential_store_for_tests(
    store: MemoryCredentialStore | None = None,
) -> MemoryCredentialStore:
    global _store
    memory = store or MemoryCredentialStore()
    _store = memory
    return memory
