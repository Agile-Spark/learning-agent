"""Rebuild legacy Goal version references without releasing migration write fences."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.adapters.db.goal_migration import (
    backfill_legacy_goal_batch,
    stale_legacy_goal_ids,
)
from app.adapters.db.models import GoalMigrationIssueRow


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch-size", type=int, default=100)
    parser.add_argument("--after-goal-id")
    parser.add_argument("--report-path", type=Path, required=True)
    parser.add_argument("--verify-frozen", action="store_true")
    args = parser.parse_args()
    if args.batch_size < 1:
        parser.error("--batch-size must be positive")
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        parser.error("DATABASE_URL is required")
    engine = create_engine(database_url, pool_pre_ping=True)
    factory = sessionmaker(bind=engine, autoflush=False)
    if args.verify_frozen:
        with factory() as session:
            stale = stale_legacy_goal_ids(session)
            issue_count = _write_report(session, args.report_path, stale)
        print(
            json.dumps(
                {
                    "mode": "verify_frozen",
                    "issues": issue_count,
                    "stale_goal_count": len(stale),
                }
            )
        )
        if stale:
            raise SystemExit(2)
        return
    cursor = args.after_goal_id
    processed = 0
    while True:
        with factory.begin() as session:
            batch = backfill_legacy_goal_batch(session, after_goal_id=cursor, limit=args.batch_size)
        processed += batch.processed
        if batch.next_goal_id is None:
            break
        cursor = batch.next_goal_id
    with factory() as session:
        stale = stale_legacy_goal_ids(session)
        issue_count = _write_report(session, args.report_path, stale)
    print(
        json.dumps(
            {
                "mode": "backfill",
                "processed": processed,
                "issues": issue_count,
                "stale_goal_count": len(stale),
                "last_goal_id": cursor,
            }
        )
    )


def _write_report(session: Session, path: Path, stale_goal_ids: list[str]) -> int:
    issues = session.scalars(
        select(GoalMigrationIssueRow).order_by(
            GoalMigrationIssueRow.goal_id, GoalMigrationIssueRow.code
        )
    )
    count = 0
    with path.open("w", encoding="utf-8") as report:
        for issue in issues:
            report.write(
                json.dumps(
                    {
                        "goal_id": issue.goal_id,
                        "code": issue.code,
                        "disposition": issue.disposition,
                        "details": issue.details,
                    }
                )
                + "\n"
            )
            count += 1
        for goal_id in stale_goal_ids:
            report.write(
                json.dumps(
                    {
                        "goal_id": goal_id,
                        "code": "BACKFILL_SOURCE_CHANGED",
                        "disposition": "open",
                    }
                )
                + "\n"
            )
    return count


if __name__ == "__main__":
    main()
