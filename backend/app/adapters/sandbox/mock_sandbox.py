"""Mock sandbox adapter (T6.2) — no real code execution; fixture/rule_eval/fixed.

Real isolation, network deny, and environment teardown are T6.1.
stdout/stderr are opaque untrusted data and must never be treated as instructions.
"""

from __future__ import annotations

from typing import Any

from app.ports.sandbox import (
    SANDBOX_STATUS_FAILED,
    SANDBOX_STATUS_SUCCEEDED,
    SANDBOX_STATUS_TIMEOUT,
    SANDBOX_STATUS_UNKNOWN,
    SandboxExecuteRequest,
    SandboxExecuteResult,
    SandboxTestCaseResult,
)

_OUTCOME_MAP = {
    "succeed": SANDBOX_STATUS_SUCCEEDED,
    "success": SANDBOX_STATUS_SUCCEEDED,
    "succeeded": SANDBOX_STATUS_SUCCEEDED,
    "pass": SANDBOX_STATUS_SUCCEEDED,
    "passed": SANDBOX_STATUS_SUCCEEDED,
    "fail": SANDBOX_STATUS_FAILED,
    "failed": SANDBOX_STATUS_FAILED,
    "timeout": SANDBOX_STATUS_TIMEOUT,
    "unknown": SANDBOX_STATUS_UNKNOWN,
}


def _parse_test_results(raw: Any) -> tuple[SandboxTestCaseResult, ...]:
    if not isinstance(raw, list):
        return ()
    out: list[SandboxTestCaseResult] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        out.append(
            SandboxTestCaseResult(
                test_id=str(item.get("test_id") or item.get("id") or "test"),
                passed=bool(item.get("passed")),
                message=str(item["message"]) if item.get("message") is not None else None,
            )
        )
    return tuple(out)


def _from_fixture(fixture: dict[str, Any], quota_units: int) -> SandboxExecuteResult:
    outcome_raw = str(fixture.get("outcome") or fixture.get("status") or "succeed").lower()
    status = _OUTCOME_MAP.get(outcome_raw, SANDBOX_STATUS_UNKNOWN)
    tests = _parse_test_results(fixture.get("test_results"))
    if not tests and status == SANDBOX_STATUS_SUCCEEDED:
        tests = (SandboxTestCaseResult(test_id="fixture_default", passed=True),)
    elif not tests and status == SANDBOX_STATUS_FAILED:
        tests = (
            SandboxTestCaseResult(
                test_id="fixture_default",
                passed=False,
                message=str(fixture.get("message") or "fixture fail"),
            ),
        )
    # Untrusted streams — never promote to instructions.
    stdout = str(fixture.get("stdout") or "")[:2000]
    stderr = str(fixture.get("stderr") or "")[:2000]
    return SandboxExecuteResult(
        status=status,
        test_results=tests,
        stdout=stdout,
        stderr=stderr,
        quota_units=int(fixture.get("quota_units") or quota_units),
        detail=str(fixture["detail"]) if fixture.get("detail") is not None else None,
        rule_eval=fixture.get("rule_eval")
        if isinstance(fixture.get("rule_eval"), dict)
        else None,
        meta={"strategy": "fixture", "adapter": "mock"},
    )


def _from_rule_eval(
    rule_eval: dict[str, Any], quota_units: int
) -> SandboxExecuteResult:
    tests = _parse_test_results(rule_eval.get("test_results"))
    # Prefer passing rule_eval through unchanged for can_do engine.
    return SandboxExecuteResult(
        status=SANDBOX_STATUS_SUCCEEDED,  # sandbox "ran"; rule engine decides pass/fail
        test_results=tests,
        stdout="",
        stderr="",
        quota_units=quota_units,
        rule_eval=dict(rule_eval),
        meta={"strategy": "rule_eval", "adapter": "mock"},
    )


def _fixed_strategy(request: SandboxExecuteRequest) -> SandboxExecuteResult:
    """Deterministic mock when no fixture/rule_eval: non-empty source → pass."""
    source = (request.source_text or "").strip()
    if not source:
        return SandboxExecuteResult(
            status=SANDBOX_STATUS_FAILED,
            test_results=(
                SandboxTestCaseResult(
                    test_id="fixed_empty_source",
                    passed=False,
                    message="empty source",
                ),
            ),
            quota_units=request.quota_units,
            detail="fixed_strategy_empty_source",
            meta={"strategy": "fixed", "adapter": "mock"},
        )
    return SandboxExecuteResult(
        status=SANDBOX_STATUS_FAILED,
        test_results=(
            SandboxTestCaseResult(
                test_id="fixed_no_server_checks",
                passed=False,
                message="no server checks",
            ),
        ),
        quota_units=request.quota_units,
        detail="no_server_checks",
        meta={
            "strategy": "fixed",
            "adapter": "mock",
            "source_checksum": request.source_checksum,
        },
    )


class MockSandboxAdapter:
    """Does not execute user code. Produces test_results from fixture/rule_eval/fixed."""

    def execute(self, request: SandboxExecuteRequest) -> SandboxExecuteResult:
        if request.fixture:
            return _from_fixture(request.fixture, request.quota_units)
        if request.rule_eval:
            return _from_rule_eval(request.rule_eval, request.quota_units)
        return _fixed_strategy(request)


_default_mock = MockSandboxAdapter()


def get_mock_sandbox() -> MockSandboxAdapter:
    return _default_mock
