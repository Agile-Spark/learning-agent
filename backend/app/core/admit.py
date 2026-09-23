"""Classroom admit gates（M7／AC-M7-01 · 云舟阶段②冻结附录 A）。

``LA_ADMIT_NEW_V2_THREAD``／``LA_ADMIT_NEW_EXECUTION_COMMANDS`` 独立可关；
拒收须带 ``admit_gate=v2_thread|execution_commands`` 标签（details＋metrics）。
"""

from __future__ import annotations

from typing import Literal

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.metrics import observe_admit_rejected

AdmitGate = Literal["v2_thread", "execution_commands"]


def assert_admit_new_v2_thread() -> None:
    """新建 v2 thread 前调用；幂等取回已有 thread 不经此门。"""
    if get_settings().la_admit_new_v2_thread:
        return
    _reject(
        gate="v2_thread",
        message="New classroom v2 threads are not admitted "
        "(LA_ADMIT_NEW_V2_THREAD=false)",
    )


def assert_admit_execution_commands() -> None:
    """新 Run／Help／依赖 Job 入队前调用；幂等回放与取消／读路径不经此门。"""
    if get_settings().la_admit_new_execution_commands:
        return
    _reject(
        gate="execution_commands",
        message="New execution commands are not admitted "
        "(LA_ADMIT_NEW_EXECUTION_COMMANDS=false)",
    )


def _reject(*, gate: AdmitGate, message: str) -> None:
    observe_admit_rejected(admit_gate=gate)
    raise AppError(
        code="ADMIT_REJECTED",
        message=message,
        status_code=503,
        details={"admit_gate": gate},
    )
