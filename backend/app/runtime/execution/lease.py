"""Fencing 校验（无业务／HTTP／FastAPI 依赖）。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.runtime.contracts import ExecutionGrant


class StaleFencingError(Exception):
    """过期／错配 fencing；由 Application 层映射为 ``STALE_FENCING`` AppError。"""

    def __init__(self, *, presented: int, current: int) -> None:
        self.presented = presented
        self.current = current
        super().__init__(
            f"fencing token rejected presented={presented} current={current}"
        )


@dataclass(frozen=True)
class LeaseClaim:
    run_id: str
    thread_id: str
    attempt_no: int
    fencing_token: int
    worker_id: str
    lease_until: datetime
    grant: ExecutionGrant


def assert_fencing_valid(*, presented: int, current: int) -> None:
    """拒绝过期／错配 fencing 的写路径。"""
    if presented != current or presented <= 0:
        raise StaleFencingError(presented=presented, current=current)
