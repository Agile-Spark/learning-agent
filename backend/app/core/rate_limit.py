"""Simple in-process rate limiter for login abuse control."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque


class SlidingWindowRateLimiter:
    """Count events per key within a fixed window (memory only)."""

    def __init__(self, *, limit: int, window_seconds: float) -> None:
        self._limit = limit
        self._window = window_seconds
        self._lock = threading.Lock()
        self._events: dict[str, deque[float]] = defaultdict(deque)

    def hit(self, key: str) -> bool:
        """Record an attempt. Return True if allowed, False if rate-limited."""
        now = time.monotonic()
        with self._lock:
            bucket = self._events[key]
            cutoff = now - self._window
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= self._limit:
                return False
            bucket.append(now)
            return True

    def clear(self) -> None:
        with self._lock:
            self._events.clear()


_login_limiter = SlidingWindowRateLimiter(limit=20, window_seconds=60.0)


def get_login_rate_limiter() -> SlidingWindowRateLimiter:
    return _login_limiter


def set_login_rate_limiter(limiter: SlidingWindowRateLimiter) -> SlidingWindowRateLimiter:
    global _login_limiter
    _login_limiter = limiter
    return _login_limiter


def reset_login_rate_limiter_for_tests(
    *,
    limit: int = 20,
    window_seconds: float = 60.0,
) -> SlidingWindowRateLimiter:
    return set_login_rate_limiter(
        SlidingWindowRateLimiter(limit=limit, window_seconds=window_seconds)
    )
