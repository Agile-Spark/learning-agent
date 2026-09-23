"""Fake／默认依赖模型适配器（仅产出结果引用，不写权威）。

IMP-18b：同一 Fake 覆盖 curriculum／profile／diagnosis；真模型接线属后续切片。
"""

from __future__ import annotations

from app.modules.dependency_job.ports.model import (
    DependencyModelPort,
    DependencyModelRequest,
    DependencyModelResult,
)


class FakeDependencyModelAdapter:
    """可注入成功／失败的 Fake；Worker 测与 E2E 用（全 task_type）。"""

    def __init__(self, *, succeed: bool = True, failure_code: str = "MODEL_FAILED") -> None:
        self.succeed = succeed
        self.failure_code = failure_code
        self.calls: list[DependencyModelRequest] = []

    def invoke(self, request: DependencyModelRequest) -> DependencyModelResult:
        self.calls.append(request)
        if self.succeed:
            return DependencyModelResult(
                succeeded=True,
                output_ref=f"out_{request.job_id}",
            )
        return DependencyModelResult(
            succeeded=False,
            failure_code=self.failure_code,
        )


# 兼容旧测例名
FakeCurriculumModelAdapter = FakeDependencyModelAdapter


def get_default_dependency_model() -> DependencyModelPort:
    return FakeDependencyModelAdapter(succeed=True)
