"""OPS-C1 依赖模型任务契约（云舟阶段② §1 终名）。

本切片实现路径用到的字段全集见各模型；未接线字段在模块 docstring／HANDOFF 注明。
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

TaskType = Literal[
    "profile_model",
    "diagnosis_model",
    "curriculum_model",
    "classroom_run",
]
# IMP-18b：依赖 Job 受理面（classroom_run 走 Classroom Run Control，不经本 Facade）
SUPPORTED_DEPENDENCY_TASK_TYPES: frozenset[str] = frozenset(
    {"profile_model", "diagnosis_model", "curriculum_model"}
)
ApplyStatus = Literal["applied", "not_applied", "superseded"]
ConcurrencyPolicy = Literal["serial", "replace_inflight", "conflict_reject"]
JobLifecycleStatus = Literal[
    "queued",
    "running",
    "succeeded",
    "failed",
    "rejected",
]

# 本轮默认（钉死）
DEFAULT_CONCURRENCY_POLICY: ConcurrencyPolicy = "conflict_reject"


class AcceptDependencyJobCommand(BaseModel):
    """API／应用受理命令（入队前置）。"""

    task_type: TaskType
    resource_id: str
    input_snapshot_ref: str
    expected_resource_version: int
    concurrency_policy: ConcurrencyPolicy = DEFAULT_CONCURRENCY_POLICY
    timeout_seconds: int = 120
    payload_ref: str | None = None
    input: dict[str, Any] = Field(default_factory=dict)


class AcceptDependencyJobResult(BaseModel):
    job_id: str
    task_type: TaskType
    resource_id: str
    status: JobLifecycleStatus
    expected_resource_version: int
    attempt: int = 1
    replayed: bool = False


class DependencyJobView(BaseModel):
    """任务权威投影（含 OPS-C1 终名字段）。"""

    job_id: str
    task_type: TaskType
    idempotency_key: str
    owner_user_id: str
    resource_id: str
    input_snapshot_ref: str
    expected_resource_version: int
    concurrency_policy: ConcurrencyPolicy
    timeout_seconds: int
    attempt: int
    fencing_token: str | None = None
    payload_ref: str | None = None
    apply_status: ApplyStatus | None = None
    failure_code: str | None = None
    status: JobLifecycleStatus
    model_output_ref: str | None = None


class ApplyModelResultCommand(BaseModel):
    """Worker 经 Facade 提交模型结果；CAS 仅在 Application 内执行。"""

    job_id: str
    fencing_token: str
    model_succeeded: bool
    model_output_ref: str | None = None
    model_failure_code: str | None = None


class ApplyModelResultView(BaseModel):
    job_id: str
    task_type: TaskType
    apply_status: ApplyStatus
    failure_code: str | None = None
    resource_id: str
    resource_version_after: int | None = None


class CurriculumResourceView(BaseModel):
    """依赖 Job 权威资源投影（plan_version ≡ expected_resource_version）。

    共享模式说明（IMP-18b）：表名仍为 curriculum_resource；
    profile_model／diagnosis_model 暂复用本行作 CAS 载体，产品级分表／字段未定。
    """

    resource_id: str
    owner_user_id: str
    plan_version: int
    content_ref: str | None = None
    active_job_id: str | None = None
