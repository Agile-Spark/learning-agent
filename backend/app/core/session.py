"""Server-side session store: in-memory with optional Redis backend."""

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


class MemorySessionStore:
    """Process-local session map. Not safe across multiple API instances."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sessions: dict[str, SessionRecord] = {}

    def get(self, session_id: str) -> SessionRecord | None:
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                return None
            if not session.is_active():
                return None
            return session

    def put(self, session: SessionRecord) -> None:
        with self._lock:
            self._sessions[session.session_id] = session

    def revoke(self, session_id: str) -> SessionRecord | None:
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                return None
            session.revoked = True
            self._sessions[session_id] = session
            return session

    def revoke_for_user(self, user_id: str) -> int:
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

        client: redis.Redis = redis.Redis.from_url(redis_url, decode_responses=True)
        self._client = client
        self._prefix = key_prefix
        # Fail fast if Redis is unreachable.
        self._client.ping()

    def _key(self, session_id: str) -> str:
        return f"{self._prefix}{session_id}"

    def get(self, session_id: str) -> SessionRecord | None:
        raw = self._client.get(self._key(session_id))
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
        ttl = max(1, int(session.expires_at - time.time()))
        payload = json.dumps(session.to_dict())
        self._client.setex(self._key(session.session_id), ttl, payload)

    def revoke(self, session_id: str) -> SessionRecord | None:
        session = self.get(session_id)
        if session is None:
            # May already be expired; try loading raw regardless of active check.
            raw = self._client.get(self._key(session_id))
            if raw is None or not isinstance(raw, str):
                return None
            parsed: Any = json.loads(raw)
            if not isinstance(parsed, dict):
                return None
            session = SessionRecord.from_dict(parsed)
        session.revoked = True
        # Keep revoked marker briefly so concurrent requests see revocation.
        remaining = max(1, int(session.expires_at - time.time()))
        self._client.setex(self._key(session_id), remaining, json.dumps(session.to_dict()))
        return session


_store: SessionStore | None = None
_store_backend: str = "memory"


def get_session_store_backend() -> str:
    return _store_backend


def init_session_store(*, redis_url: str | None) -> SessionStore:
    """Create the process-wide session store (Redis if reachable, else memory)."""
    global _store, _store_backend
    if redis_url:
        try:
            store: SessionStore = RedisSessionStore(redis_url)
            _store = store
            _store_backend = "redis"
            logger.info(
                "session_store_ready",
                extra={"backend": "redis"},
            )
            return store
        except Exception as exc:
            # ConnectionError / Timeout / auth failures → memory fallback.
            logger.warning(
                "session_store_redis_unavailable",
                extra={
                    "backend": "memory",
                    "reason": type(exc).__name__,
                    "note": "in-memory sessions are not multi-instance safe",
                },
            )
            _ = exc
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
        return init_session_store(redis_url=None)
    return _store


def reset_session_store_for_tests(store: SessionStore | None = None) -> SessionStore:
    """Replace the global store (tests only)."""
    global _store, _store_backend
    _store = store if store is not None else MemorySessionStore()
    _store_backend = "memory"
    return _store
