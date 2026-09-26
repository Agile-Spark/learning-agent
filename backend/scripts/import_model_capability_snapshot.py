"""Import a probe snapshot into the durable capability store."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from app.adapters.db.engine import init_engine
from app.adapters.db.llm_ledger import SqlAlchemyCapabilitySnapshotStore
from app.ports.model_capabilities import CapabilitySnapshot


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--database-url", default=os.getenv("DATABASE_URL", ""))
    args = parser.parse_args(argv)
    if not args.database_url.strip():
        print("DATABASE_URL is required", file=sys.stderr)
        return 2
    try:
        payload = json.loads(args.snapshot.read_text(encoding="utf-8"))
        if isinstance(payload, dict) and isinstance(payload.get("snapshot"), dict):
            payload = payload["snapshot"]
        snapshot = CapabilitySnapshot.from_dict(payload)
    except (OSError, TypeError, ValueError, json.JSONDecodeError) as exc:
        print(f"invalid capability snapshot: {type(exc).__name__}", file=sys.stderr)
        return 2
    if snapshot.probe_status != "accepted":
        print("capability snapshot probe_status must be accepted", file=sys.stderr)
        return 2
    if snapshot.probe_attempts < 1 or not snapshot.probe_consistent:
        print("capability snapshot probe evidence must be stable", file=sys.stderr)
        return 2
    init_engine(args.database_url)
    SqlAlchemyCapabilitySnapshotStore().put(snapshot)
    print(
        json.dumps(
            {
                "status": "imported",
                "provider": snapshot.provider,
                "model": snapshot.model,
                "transport": snapshot.transport,
                "evidence_version": snapshot.evidence_version,
                "expires_at": snapshot.expires_at.isoformat(),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
