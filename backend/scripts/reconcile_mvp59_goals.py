"""Apply explicit human reconciliation evidence; dry-run by default."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.adapters.db.goal_reconciliation import reconcile_goal


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--evidence", type=Path, required=True)
    p.add_argument("--report-path", type=Path, required=True)
    p.add_argument("--apply", action="store_true")
    p.add_argument("--expected-source-hash")
    a = p.parse_args()
    url = os.environ.get("DATABASE_URL")
    if not url:
        p.error("DATABASE_URL is required")
    factory = sessionmaker(bind=create_engine(url, pool_pre_ping=True), autoflush=False)
    evidence = json.loads(a.evidence.read_text(encoding="utf-8"))
    rows = evidence if isinstance(evidence, list) else [evidence]
    report = []
    blocked = False
    for item in rows:
        with factory.begin() as session:
            result = reconcile_goal(
                session,
                goal_id=str(item["goal_id"]),
                owner_user_id=str(item["owner_user_id"]),
                auditor=str(item.get("auditor") or ""),
                basis=str(item.get("basis") or ""),
                counts=dict(item.get("counts") or {}),
                topic=item.get("topic"),
                expected_source_hash=item.get("source_hash") or a.expected_source_hash,
                reviewed_issues=dict(item.get("reviewed_issues") or {}),
            )
            report.append(
                {
                    "goal_id": result.goal_id,
                    "status": result.status,
                    "issue_codes": result.issue_codes,
                }
            )
            if not a.apply:
                session.rollback()
                report[-1]["status"] = "would_apply" if result.status == "ready" else result.status
            blocked = blocked or result.status == "blocked"
    a.report_path.write_text(
        "\n".join(json.dumps(x, ensure_ascii=False) for x in report) + "\n", encoding="utf-8"
    )
    summary = {
        "processed": len(report),
        "apply": a.apply,
        "ready": sum(1 for item in report if item["status"] in {"ready", "would_apply"}),
        "blocked": sum(1 for item in report if item["status"] == "blocked"),
        "results": report,
    }
    print(json.dumps(summary, ensure_ascii=False))
    if a.apply and blocked:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
