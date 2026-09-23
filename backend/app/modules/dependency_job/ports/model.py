"""依赖模型执行 Port（Worker 调；结果只回传，不写权威）。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class DependencyModelRequest:
    job_id: str
    task_type: str
    resource_id: str
    input_snapshot_ref: str
    expected_resource_version: int
    input_payload: dict[str, Any]


@dataclass(frozen=True)
class DependencyModelResult:
    succeeded: bool
    output_ref: str | None = None
    failure_code: str | None = None


class DependencyModelPort(Protocol):
    def invoke(self, request: DependencyModelRequest) -> DependencyModelResult: ...
