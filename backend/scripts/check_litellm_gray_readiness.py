"""Check LiteLLM local dev switch prerequisites without external calls."""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.application.litellm_readiness import evaluate_litellm_readiness
from app.core.config import get_settings
from app.ports.model_capabilities import CapabilitySnapshot


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--evidence-version", default="probe-v1")
    args = parser.parse_args(argv)

    snapshot = _load_snapshot(args.snapshot)
    checks = evaluate_litellm_readiness(
        get_settings(),
        snapshot,
        evidence_version=args.evidence_version,
        now=datetime.now(UTC),
    )
    ready = all(check.status == "passed" for check in checks)
    print(
        json.dumps(
            {
                "ready": ready,
                "checks": [
                    {
                        "name": check.name,
                        "status": check.status,
                        "reason": check.reason,
                    }
                    for check in checks
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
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


if __name__ == "__main__":
    raise SystemExit(main())
