"""Runtime 契约类型（与业务 journal／Run 状态解耦的执行侧形状）。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class ExecutionGrant:
    """执行权凭证占位（H2 SB-08b）；完整 Grant 留给后续切片。"""

    run_id: str
    attempt_no: int
    fencing_token: int
    worker_id: str
    lease_until: datetime
