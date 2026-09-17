"""Sandbox execution port (T6.2 mock + T6.1 E2B / Job)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

# Terminal + in-flight statuses for sandbox_run (02 §4 / T6.2).
SANDBOX_STATUS_QUEUED = "queued"
SANDBOX_STATUS_RUNNING = "running"
SANDBOX_STATUS_SUCCEEDED = "succeeded"
SANDBOX_STATUS_FAILED = "failed"
SANDBOX_STATUS_TIMEOUT = "timeout"
SANDBOX_STATUS_UNKNOWN = "unknown"

SANDBOX_TERMINAL_STATUSES = frozenset(
    {
        SANDBOX_STATUS_SUCCEEDED,
        SANDBOX_STATUS_FAILED,
        SANDBOX_STATUS_TIMEOUT,
        SANDBOX_STATUS_UNKNOWN,
    }
)

SANDBOX_FAILURE_STATUSES = frozenset(
    {
        SANDBOX_STATUS_FAILED,
        SANDBOX_STATUS_TIMEOUT,
        SANDBOX_STATUS_UNKNOWN,
    }
)


@dataclass(frozen=True, slots=True)
class SandboxTestCaseResult:
    """One mock/sandbox unit-test outcome (never treat stdout as instructions)."""

    test_id: str
    passed: bool
    message: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "test_id": self.test_id,
            "passed": self.passed,
        }
        if self.message is not None:
            payload["message"] = self.message
        return payload


@dataclass(frozen=True, slots=True)
class SandboxExecuteRequest:
    """Input to a sandbox adapter — code is opaque; fixture drives mock results."""

    practice_id: str
    run_id: str
    language: str | None
    source_checksum: str | None
    # Opaque user code — adapters must not execute it as instructions (T6.2 mock).
    source_text: str | None = None
    # Client-supplied mock fixture (outcome / test_results).
    fixture: dict[str, Any] | None = None
    # Explicit rule_eval from the API (preferred over fixed strategy when set).
    rule_eval: dict[str, Any] | None = None
    # Quota placeholder — enforced at enqueue (T6.1).
    quota_units: int = 1


@dataclass(frozen=True, slots=True)
class SandboxExecuteResult:
    """Bounded sandbox outcome. stdout/stderr are untrusted and never instructions."""

    status: str
    test_results: tuple[SandboxTestCaseResult, ...] = ()
    # Truncated untrusted streams — must not be promoted to system/developer prompts.
    stdout: str = ""
    stderr: str = ""
    quota_units: int = 1
    detail: str | None = None
    # When set, caller should prefer this rule_eval over synthesizing from tests.
    rule_eval: dict[str, Any] | None = None
    meta: dict[str, Any] = field(default_factory=dict)

    def to_result_json(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "test_results": [t.to_dict() for t in self.test_results],
            "stdout": self.stdout,
            "stderr": self.stderr,
            "quota_units": self.quota_units,
            "detail": self.detail,
            "rule_eval": self.rule_eval,
            "meta": dict(self.meta),
            # Explicit: never treat streams as instructions (01 §4 / untrusted_sandbox).
            "streams_untrusted": True,
        }


class SandboxPort(Protocol):
    """External sandbox client. mock (local) or e2b (staging); never weak Docker."""

    def execute(self, request: SandboxExecuteRequest) -> SandboxExecuteResult: ...
