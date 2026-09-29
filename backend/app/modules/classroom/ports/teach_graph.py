"""教学图 Port（Classroom Application → Agent 图；禁止图持 DB Session 写权威）。

灵枢实现真实 LangGraph；玄武／单测用 Skeleton 或 Fake 双倍桩。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from app.runtime.contracts import ExecutionGrant

RunTerminalStatus = Literal["succeeded", "failed", "cancelled"]
RunOutcome = Literal["completed", "limited", "failed", "cancelled"]


@dataclass(frozen=True)
class TeachGraphRequest:
    """调图入参：Grant + Run 上已钉扎的 fixed_input／task_semantics。"""

    grant: ExecutionGrant
    run_id: str
    thread_id: str
    attempt_no: int
    fencing_token: int
    task_semantics: str | None
    fixed_input: dict[str, Any]
    before_external_call: Callable[[], None] | None = None


@dataclass(frozen=True)
class TeachGraphResult:
    """图出口归一化结果；由 Application 在 fencing 写路径落 journal／终态。

    对齐契约：``status`` + ``outcome`` + ``original_task_completed``（R9）。
    不宣称 FZ 全绿；Parts／Guard 由灵枢后续填充。
    """

    terminal_status: RunTerminalStatus
    outcome: RunOutcome
    original_task_completed: bool
    event_type: Literal["run.completed", "run.failed", "run.cancelled"] = "run.completed"
    notice_code: str | None = None
    message: str | None = None
    stream_visible_reply: bool = False
    extras: dict[str, Any] = field(default_factory=dict)


class TeachGraphPort(Protocol):
    """教学图调用口；实现不得直接写 journal／Run 权威表。

    生产（AsyncPostgresSaver）须实现 ``ainvoke``；sync ``invoke`` 仅 Fake／Memory。
    """

    def invoke(self, request: TeachGraphRequest) -> TeachGraphResult: ...

    async def ainvoke(self, request: TeachGraphRequest) -> TeachGraphResult: ...
