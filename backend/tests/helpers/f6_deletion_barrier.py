"""F6／删除写屏障 · 测试夹具 Fake（IMP-7c）。

仅供单测／演练注入。禁止生产镜像挂载 hang 钩子（R-OPS-09）。
生产路径应调用 ``assert_user_writes_allowed``（或等价 Port），不得 import 本模块。
"""

from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass, field
from typing import Literal

from app.core.errors import AppError

WriteSurface = Literal[
    "business",
    "journal",
    "draft",
    "checkpoint",
]

# Surfaces that must reject after deletion freeze (H1 / L4-4).
ALL_SURFACES: tuple[WriteSurface, ...] = (
    "business",
    "journal",
    "draft",
    "checkpoint",
)


@dataclass
class FakeDeletionWriteBarrier:
    """In-memory freeze + reject-write + optional hang (test-only).

    Hang is gated by ``LA_F6_HANG_HOOK=1`` **and** ``allow_hang=True`` so a
    production mis-set env alone cannot pause writers if this class were ever
    imported by mistake.
    """

    allow_hang: bool = False
    refuse_window_seconds: float = 3600.0
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    _frozen_at: dict[str, float] = field(default_factory=dict, repr=False)
    _reject_counts: dict[str, int] = field(default_factory=dict, repr=False)
    _hang_armed: bool = field(default=False, repr=False)
    _hang_event: threading.Event = field(default_factory=threading.Event, repr=False)

    def freeze(self, user_id: str, *, at: float | None = None) -> None:
        with self._lock:
            self._frozen_at[user_id] = at if at is not None else time.monotonic()

    def is_frozen(self, user_id: str) -> bool:
        with self._lock:
            return user_id in self._frozen_at

    def reject_count(self, user_id: str) -> int:
        with self._lock:
            return self._reject_counts.get(user_id, 0)

    def assert_writes_allowed(self, user_id: str, surface: WriteSurface) -> None:
        """Call immediately before committing authoritative writes on ``surface``."""
        if surface not in ALL_SURFACES:
            raise ValueError(f"unknown write surface: {surface}")

        self._maybe_hang_after_freeze_check()

        with self._lock:
            if user_id not in self._frozen_at:
                return
            self._reject_counts[user_id] = self._reject_counts.get(user_id, 0) + 1

        raise AppError(
            code="DELETION_IN_PROGRESS",
            message=(
                "Account deletion is in progress; writes are frozen "
                f"(surface={surface})"
            ),
            status_code=409,
            details={"code": "DELETION_IN_PROGRESS", "surface": surface},
        )

    def try_clear_freeze(self, user_id: str, *, now: float | None = None) -> None:
        """Refuse premature unfreeze / tombstone clear (COND-MJ-03 / F6c)."""
        ts = now if now is not None else time.monotonic()
        with self._lock:
            frozen_at = self._frozen_at.get(user_id)
            if frozen_at is None:
                return
            elapsed = ts - frozen_at
            if elapsed < self.refuse_window_seconds:
                raise AppError(
                    code="DELETION_FREEZE_ACTIVE",
                    message=(
                        "Refuse premature unfreeze: write-barrier window "
                        "not elapsed (AC-H1-04)"
                    ),
                    status_code=409,
                    details={
                        "code": "DELETION_FREEZE_ACTIVE",
                        "elapsed_s": elapsed,
                        "window_s": self.refuse_window_seconds,
                    },
                )
            del self._frozen_at[user_id]

    def arm_hang_after_freeze_check(self) -> None:
        """Arm F6-HANG: pause between freeze-check and commit (DRILL-F6)."""
        if not self.allow_hang:
            raise RuntimeError("hang hook disabled (R-OPS-09); set allow_hang=True")
        if os.environ.get("LA_F6_HANG_HOOK") != "1":
            raise RuntimeError("LA_F6_HANG_HOOK!=1; refuse to arm production hang")
        with self._lock:
            self._hang_armed = True
            self._hang_event.clear()

    def release_hang(self) -> None:
        self._hang_event.set()

    def _maybe_hang_after_freeze_check(self) -> None:
        with self._lock:
            armed = self._hang_armed and self.allow_hang
        if not armed:
            return
        if os.environ.get("LA_F6_HANG_HOOK") != "1":
            return
        # Test-only pause; production builds must never reach here.
        self._hang_event.wait(timeout=30.0)
        with self._lock:
            self._hang_armed = False
