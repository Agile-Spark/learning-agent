"""Test double that is not the product mock gate.

Results are not product-pass evidence. They only let existing practice
fixtures exercise the worker without a live E2B key.
"""

from __future__ import annotations

from typing import Any

from app.adapters.sandbox.mock_sandbox import MockSandboxAdapter
from app.ports.sandbox import SandboxExecuteRequest, SandboxExecuteResult


class IsolatedFixtureSandbox:
    """Delegates outcomes to the mock strategies, but marks the run isolated."""

    def __init__(self) -> None:
        self._inner = MockSandboxAdapter()

    def execute(self, request: SandboxExecuteRequest) -> SandboxExecuteResult:
        result = self._inner.execute(request)
        meta: dict[str, Any] = dict(result.meta or {})
        meta["adapter"] = "e2b"
        meta["isolated"] = True
        meta["test_double"] = True
        return SandboxExecuteResult(
            status=result.status,
            test_results=result.test_results,
            stdout=result.stdout,
            stderr=result.stderr,
            quota_units=result.quota_units,
            detail=result.detail,
            rule_eval=result.rule_eval,
            meta=meta,
        )
