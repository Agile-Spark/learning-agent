"""可丢 Redis.notify 通道（N 域）：进程内实现 + 演练注入。

权威仍在 PG／Memory journal；notify 失败 → 调用方 journal 补读。
**不**与 ``redis_session`` 共用同一 fail-closed 路径。
"""

from __future__ import annotations

import threading
from collections import defaultdict

from app.core.logging import get_logger
from app.core.redis_fault import is_notify_fault_active, record_redis_fault

logger = get_logger("learningagent.redis_notify")

_n_miss_recorded: bool = False


class RedisNotifyUnavailableError(RuntimeError):
    """Raised when notify／PubSub path is unavailable (drill or live)."""


def _record_notify_miss_once() -> None:
    global _n_miss_recorded
    if not _n_miss_recorded:
        record_redis_fault("N", reason="notify_miss")
        _n_miss_recorded = True


class InProcessRedisNotify:
    """Process-local wake bus standing in for Redis PubSub / notify keys."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._events: dict[str, threading.Event] = defaultdict(threading.Event)

    def publish_wake(self, channel: str) -> bool:
        """Signal waiters. Returns False on notify-domain fault (no raise)."""
        if is_notify_fault_active():
            _record_notify_miss_once()
            logger.info(
                "redis_notify_publish_skipped",
                extra={
                    "channel": channel,
                    "redis_fault_domain": "N",
                    "reason": "notify_miss",
                },
            )
            return False
        with self._lock:
            ev = self._events[channel]
            ev.set()
        return True

    def wait_wake(self, channel: str, *, timeout: float) -> bool:
        """Wait for wake. Faulted N → immediate miss (caller polls journal)."""
        if is_notify_fault_active():
            _record_notify_miss_once()
            return False
        with self._lock:
            ev = self._events[channel]
        signaled = bool(ev.wait(timeout=max(0.0, timeout)))
        if signaled:
            ev.clear()
        return signaled

    def check_status(self) -> str:
        """Ready 探针：``ok`` | ``degraded``（N 演练）。

        ``degraded`` **不得** 单独把 ready 打成 not-ready（AC-M6-N）。
        """
        if is_notify_fault_active():
            return "degraded"
        return "ok"

    def clear(self) -> None:
        with self._lock:
            self._events.clear()


_notify: InProcessRedisNotify | None = None


def get_redis_notify() -> InProcessRedisNotify:
    global _notify
    if _notify is None:
        _notify = InProcessRedisNotify()
    return _notify


def init_redis_notify() -> InProcessRedisNotify:
    global _notify, _n_miss_recorded
    _n_miss_recorded = False
    _notify = InProcessRedisNotify()
    return _notify


def reset_redis_notify_for_tests() -> InProcessRedisNotify:
    return init_redis_notify()


def classroom_wake_channel(thread_id: str) -> str:
    return f"classroom:wake:{thread_id}"


def publish_classroom_wake(thread_id: str) -> bool:
    return get_redis_notify().publish_wake(classroom_wake_channel(thread_id))


def wait_classroom_wake(thread_id: str, *, timeout: float) -> bool:
    return get_redis_notify().wait_wake(
        classroom_wake_channel(thread_id),
        timeout=timeout,
    )
