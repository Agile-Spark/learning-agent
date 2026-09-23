"""Server-side session store: Redis (local default) or Memory (tests only)."""

from __future__ import annotations

import json
import threading
import time
from dataclasses import asdict, dataclass
from typing import Any, Protocol

from app.core.logging import get_logger

logger = get_logger("learningagent.session")


@dataclass
class SessionRecord:
    """Persisted session fields (architecture 02 §3.1 / T1.1)."""

    session_id: str
    user_id: str
    created_at: float
    expires_at: float
    revoked: bool
    csrf_secret: str

    def is_active(self, *, now: float | None = None) -> bool:
        ts = time.time() if now is None else now
        return not self.revoked and self.expires_at > ts

    def to_dict(self) -> dict[str, object]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SessionRecord:
        return cls(
            session_id=str(data["session_id"]),
            user_id=str(data["user_id"]),
            created_at=float(data["created_at"]),
            expires_at=float(data["expires_at"]),
            revoked=bool(data["revoked"]),
            csrf_secret=str(data["csrf_secret"]),
        )


class SessionStore(Protocol):
    def get(self, session_id: str) -> SessionRecord | None: ...

    def put(self, session: SessionRecord) -> None: ...

    def revoke(self, session_id: str) -> SessionRecord | None: ...


class SessionStoreUnavailableError(RuntimeError):
    """Raised when Redis is required but unavailable (no Memory fallback)."""


def _guard_session_authority() -> None:
    """F2b／S：演练或真实会话权威不可用时 fail-closed。"""
    from app.core.redis_fault import is_session_fault_active, record_redis_fault

    if is_session_fault_active():
        record_redis_fault("S", reason="session_store_fail")
        raise SessionStoreUnavailableError(
            "session store unavailable (redis_fault_domain=S)"
        )


class UnavailableSessionStore:
    """Fail-closed store: every op raises (strict Redis path)."""

    def get(self, session_id: str) -> SessionRecord | None:
        _ = session_id
        _guard_session_authority()
        raise SessionStoreUnavailableError("session store unavailable (redis required)")

    def put(self, session: SessionRecord) -> None:
        _ = session
        _guard_session_authority()
        raise SessionStoreUnavailableError("session store unavailable (redis required)")

    def revoke(self, session_id: str) -> SessionRecord | None:
        _ = session_id
        _guard_session_authority()
        raise SessionStoreUnavailableError("session store unavailable (redis required)")


class MemorySessionStore:
    """Process-local session map. Not safe across multiple API instances."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sessions: dict[str, SessionRecord] = {}

    def get(self, session_id: str) -> SessionRecord | None:
        _guard_session_authority()
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                return None
            if not session.is_active():
                return None
            return session

    def put(self, session: SessionRecord) -> None:
        _guard_session_authority()
        with self._lock:
            self._sessions[session.session_id] = session

    def revoke(self, session_id: str) -> SessionRecord | None:
        _guard_session_authority()
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                return None
            session.revoked = True
            self._sessions[session_id] = session
            return session

    def revoke_for_user(self, user_id: str) -> int:
        _guard_session_authority()
        with self._lock:
            count = 0
            for session in self._sessions.values():
                if session.user_id == user_id and not session.revoked:
                    session.revoked = True
                    count += 1
            return count

    def clear(self) -> None:
        """Test helper."""
        with self._lock:
            self._sessions.clear()


class RedisSessionStore:
    """Redis-backed sessions; key TTL matches session expiry."""

    def __init__(self, redis_url: str, *, key_prefix: str = "la:session:") -> None:
        import redis

        client: redis.Redis = redis.Redis.from_url(
            redis_url,
            decode_responses=True,
            socket_connect_timeout=2.0,
            socket_timeout=2.0,
        )
        self._client = client
        self._prefix = key_prefix
        self._user_index_prefix = "la:user_sessions:"
        # Fail fast if Redis is unreachable.
        self._client.ping()

    def _key(self, session_id: str) -> str:
        return f"{self._prefix}{session_id}"

    def _user_index_key(self, user_id: str) -> str:
        return f"{self._user_index_prefix}{user_id}"

    def ping(self) -> None:
        _guard_session_authority()
        self._client.ping()

    def get(self, session_id: str) -> SessionRecord | None:
        _guard_session_authority()
        try:
            raw = self._client.get(self._key(session_id))
        except Exception as exc:
            raise SessionStoreUnavailableError(
                f"redis get failed: {type(exc).__name__}"
            ) from exc
        if raw is None:
            return None
        if not isinstance(raw, str):
            return None
        parsed: Any = json.loads(raw)
        if not isinstance(parsed, dict):
            return None
        session = SessionRecord.from_dict(parsed)
        if not session.is_active():
            return None
        return session

    def put(self, session: SessionRecord) -> None:
        _guard_session_authority()
        ttl = max(1, int(session.expires_at - time.time()))
        payload = json.dumps(session.to_dict())
        try:
            pipe = self._client.pipeline()
            pipe.setex(self._key(session.session_id), ttl, payload)
            pipe.sadd(self._user_index_key(session.user_id), session.session_id)
            pipe.expire(self._user_index_key(session.user_id), ttl)
            pipe.execute()
        except Exception as exc:
            raise SessionStoreUnavailableError(
                f"redis put failed: {type(exc).__name__}"
            ) from exc

    def revoke(self, session_id: str) -> SessionRecord | None:
        _guard_session_authority()
        try:
            raw = self._client.get(self._key(session_id))
            if raw is None or not isinstance(raw, str):
                return None
            parsed: Any = json.loads(raw)
            if not isinstance(parsed, dict):
                return None
            session = SessionRecord.from_dict(parsed)
            session.revoked = True
            remaining = max(1, int(session.expires_at - time.time()))
            self._client.setex(
                self._key(session_id), remaining, json.dumps(session.to_dict())
            )
            return session
        except SessionStoreUnavailableError:
            raise
        except Exception as exc:
            raise SessionStoreUnavailableError(
                f"redis revoke failed: {type(exc).__name__}"
            ) from exc

    def revoke_for_user(self, user_id: str) -> int:
        """Revoke all tracked sessions for a user (镇岳 SHOULD / login fixation)."""
        _guard_session_authority()
        try:
            index_key = self._user_index_key(user_id)
            raw_ids = self._client.smembers(index_key)
            # redis-py sync client returns set[str]; stubs may widen to Awaitable.
            members = list(raw_ids) if isinstance(raw_ids, set | list | tuple) else []
            session_ids = [sid for sid in members if isinstance(sid, str)]
            if not session_ids:
                return 0
            count = 0
            for sid in session_ids:
                if self.revoke(sid) is not None:
                    count += 1
            self._client.delete(index_key)
            return count
        except SessionStoreUnavailableError:
            raise
        except Exception as exc:
            raise SessionStoreUnavailableError(
                f"redis revoke_for_user failed: {type(exc).__name__}"
            ) from exc


_store: SessionStore | None = None
_store_backend: str = "memory"


def get_session_store_backend() -> str:
    return _store_backend


def check_redis(*, redis_url: str | None = None) -> str:
    """Probe Redis **session** domain. Returns ``ok`` | ``fail`` | ``skipped``.

    Drill ``LA_DRILL_REDIS_FAULT=session`` forces ``fail`` (F2b／S).
    Notify-only drill does **not** fail this probe (F2a／N).
    """
    from app.core.redis_fault import is_session_fault_active

    if is_session_fault_active():
        # Ready probe: fail-closed without spamming metric on every scrape.
        return "fail"
    if _store_backend == "redis" and isinstance(_store, RedisSessionStore):
        try:
            _store.ping()
            return "ok"
        except Exception:
            return "fail"
    if _store_backend == "unavailable":
        return "fail"
    if redis_url:
        # URL configured but we are not on redis backend → fail (strict) or check live.
        try:
            import redis

            client = redis.Redis.from_url(
                redis_url,
                decode_responses=True,
                socket_connect_timeout=1.0,
                socket_timeout=1.0,
            )
            client.ping()
            return "ok"
        except Exception:
            return "fail"
    if _store_backend == "memory":
        return "skipped"
    return "fail"


def init_session_store(
    *,
    redis_url: str | None,
    persistence_strict: bool = False,
) -> SessionStore:
    """Create the process-wide session store.

    Strict mode (local default): Redis required; never silently fall back to Memory
    when ``REDIS_URL`` is set or required. Tests use ``persistence_strict=False``.
    """
    global _store, _store_backend

    if redis_url:
        try:
            store: SessionStore = RedisSessionStore(redis_url)
            _store = store
            _store_backend = "redis"
            logger.info("session_store_ready", extra={"backend": "redis"})
            return store
        except Exception as exc:
            if persistence_strict:
                logger.error(
                    "session_store_redis_required_unavailable",
                    extra={
                        "backend": "unavailable",
                        "reason": type(exc).__name__,
                        "note": "PERSISTENCE_STRICT forbids silent Memory fallback",
                    },
                )
                _store = UnavailableSessionStore()
                _store_backend = "unavailable"
                return _store
            logger.warning(
                "session_store_redis_unavailable",
                extra={
                    "backend": "memory",
                    "reason": type(exc).__name__,
                    "note": "non-strict: in-memory sessions are not multi-instance safe",
                },
            )
            _ = exc

    if persistence_strict:
        # Local main path requires Redis; do not pretend Memory is fine.
        logger.error(
            "session_store_redis_url_required",
            extra={
                "backend": "unavailable",
                "note": "PERSISTENCE_STRICT=true requires REDIS_URL",
            },
        )
        _store = UnavailableSessionStore()
        _store_backend = "unavailable"
        return _store

    store = MemorySessionStore()
    _store = store
    _store_backend = "memory"
    logger.info(
        "session_store_ready",
        extra={
            "backend": "memory",
            "note": "not multi-instance safe; set REDIS_URL for shared sessions",
        },
    )
    return store


def get_session_store() -> SessionStore:
    global _store
    if _store is None:
        return init_session_store(redis_url=None, persistence_strict=False)
    return _store


def reset_session_store_for_tests(store: SessionStore | None = None) -> SessionStore:
    """Replace the global store (tests only)."""
    global _store, _store_backend
    _store = store if store is not None else MemorySessionStore()
    _store_backend = "memory"
    return _store
