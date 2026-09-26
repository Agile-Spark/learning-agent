"""Validate the complete LiteLLM gray evidence bundle without external calls."""

from __future__ import annotations

import argparse
import json
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.application.litellm_readiness import evaluate_litellm_readiness
from app.core.config import get_settings
from app.ports.model_capabilities import CapabilitySnapshot
from scripts.check_litellm_dependency_gate import (
    REQUIRED_TOOLS,
    _dependency_report_checks,
    _installed_evidence,
    evaluate_dependency_gate,
)
from scripts.check_litellm_observability_baseline import inspect_baseline
from scripts.fingerprint_litellm_gray_config import build_fingerprint_payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--evidence-dir", type=Path, required=True)
    parser.add_argument("--evidence-version", default="probe-v1")
    parser.add_argument("--metrics-file", type=Path)
    parser.add_argument("--durable-ledger-report", type=Path)
    parser.add_argument("--p95-threshold-ms", type=float, default=30_000.0)
    parser.add_argument("--error-rate-threshold", type=float, default=0.05)
    parser.add_argument("--min-attempts", type=int, default=1)
    args = parser.parse_args(argv)

    settings = get_settings()
    snapshot = _load_snapshot(args.snapshot)
    readiness = evaluate_litellm_readiness(
        settings,
        snapshot,
        evidence_version=args.evidence_version,
        now=datetime.now(UTC),
    )
    dependency = _dependency_result(args.evidence_dir)
    observability = _observability_result(
        args.metrics_file,
        p95_threshold_ms=args.p95_threshold_ms,
        error_rate_threshold=args.error_rate_threshold,
        min_attempts=args.min_attempts,
    )
    durable = _durable_result(args.durable_ledger_report)
    ready = (
        all(check.status == "passed" for check in readiness)
        and bool(dependency["ready"])
        and (observability is None or bool(observability["ready"]))
        and (durable is None or bool(durable["ready"]))
    )
    result = {
        "ready": ready,
        "evidence_schema_version": "litellm-gray-evidence-v1",
        "generated_at": datetime.now(UTC).isoformat(),
        "configuration": build_fingerprint_payload(settings),
        "readiness": [
            {
                "name": check.name,
                "status": check.status,
                "reason": check.reason,
            }
            for check in readiness
        ],
        "dependency": dependency,
    }
    if observability is not None:
        result["observability"] = observability
    if durable is not None:
        result["durable_ledger"] = durable
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if ready else 1


def _load_snapshot(path: Path) -> CapabilitySnapshot | None:
    try:
        payload: Any = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(payload, dict) and isinstance(payload.get("snapshot"), dict):
            payload = payload["snapshot"]
        if not isinstance(payload, dict):
            return None
        return CapabilitySnapshot.from_dict(payload)
    except (OSError, TypeError, ValueError, json.JSONDecodeError):
        return None


def _dependency_result(evidence_dir: Path) -> dict[str, Any]:
    installed_version, license_file_present, package_size_bytes = _installed_evidence()
    pyproject = Path("pyproject.toml")
    lock = Path("uv.lock")
    report_checks = _dependency_report_checks(evidence_dir)
    return evaluate_dependency_gate(
        pyproject_path=pyproject,
        lock_path=lock,
        installed_version=installed_version,
        license_file_present=license_file_present,
        package_size_bytes=package_size_bytes,
        available_tools={tool: shutil.which(tool) is not None for tool in REQUIRED_TOOLS},
        report_checks=report_checks,
        require_reports=True,
    )


def _observability_result(
    metrics_file: Path | None,
    *,
    p95_threshold_ms: float,
    error_rate_threshold: float,
    min_attempts: int,
) -> dict[str, Any] | None:
    if metrics_file is None:
        return None
    try:
        payload = metrics_file.read_text(encoding="utf-8")
    except OSError as exc:
        return {"ready": False, "reason": type(exc).__name__}
    return inspect_baseline(
        payload,
        p95_threshold_ms=p95_threshold_ms,
        error_rate_threshold=error_rate_threshold,
        min_attempts=min_attempts,
    )


def _durable_result(report_file: Path | None) -> dict[str, Any] | None:
    if report_file is None:
        return None
    try:
        payload = json.loads(report_file.read_text(encoding="utf-8"))
    except (OSError, TypeError, ValueError, json.JSONDecodeError) as exc:
        return {"ready": False, "reason": type(exc).__name__}
    if not isinstance(payload, dict):
        return {"ready": False, "reason": "invalid_report"}
    if payload.get("evidence_version") != "litellm-durable-ledger-v1":
        return {"ready": False, "reason": "evidence_version_invalid"}
    database = payload.get("database")
    if not isinstance(database, dict) or database.get("status") != "ok":
        return {"ready": False, "reason": "database_not_ready"}
    counts = payload.get("counts")
    if not isinstance(counts, dict):
        return {"ready": False, "reason": "counts_missing"}
    required = ("capability", "attempt", "budget")
    normalized: dict[str, int] = {}
    for kind in required:
        value = counts.get(kind)
        if not isinstance(value, int | float) or value < 1:
            return {"ready": False, "reason": f"{kind}_empty"}
        normalized[kind] = int(value)
    return {
        "ready": payload.get("ready") is True,
        "evidence_version": payload.get("evidence_version"),
        "database_status": (payload.get("database") or {}).get("status"),
        "counts": normalized,
    }


if __name__ == "__main__":
    raise SystemExit(main())
