"""Check durable LiteLLM ledger connectivity and query counts without exposing DSNs."""

from __future__ import annotations

import argparse
import json
import os
from typing import Any

from sqlalchemy import func, select

from app.adapters.db.engine import get_engine, init_engine, reset_engine_for_tests
from app.adapters.db.models import DurableRecord

_KINDS = {
    "capability": "llm_capability_snapshot",
    "attempt": "llm_attempt",
    "budget": "llm_budget",
}


def inspect_durable_ledger(*, database_url: str, require_nonempty: bool = False) -> dict[str, Any]:
    """Query all LLM ledger kinds and return safe, low-cardinality evidence."""

    if not database_url.strip():
        return {
            "evidence_version": "litellm-durable-ledger-v1",
            "ready": False,
            "database": {"status": "failed", "reason": "DATABASE_URL_missing"},
            "counts": {},
        }

    try:
        init_engine(database_url)
        engine = get_engine()
        if engine is None:
            return {
                "evidence_version": "litellm-durable-ledger-v1",
                "ready": False,
                "database": {"status": "failed", "reason": "engine_unavailable"},
                "counts": {},
            }
        with engine.connect() as connection:
            counts = {
                name: int(
                    connection.execute(
                        select(func.count())
                        .select_from(DurableRecord)
                        .where(DurableRecord.kind == kind)
                    ).scalar_one()
                )
                for name, kind in _KINDS.items()
            }
    except Exception as exc:
        return {
            "evidence_version": "litellm-durable-ledger-v1",
            "ready": False,
            "database": {"status": "failed", "reason": type(exc).__name__},
            "counts": {},
        }
    finally:
        reset_engine_for_tests()

    ready = not require_nonempty or all(counts.values())
    result: dict[str, Any] = {
        "evidence_version": "litellm-durable-ledger-v1",
        "ready": ready,
        "database": {"status": "ok"},
        "counts": counts,
        "queried_kinds": dict(_KINDS),
    }
    if require_nonempty and not ready:
        result["reason"] = "one_or_more_ledger_kinds_empty"
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", default=os.getenv("DATABASE_URL", ""))
    parser.add_argument(
        "--require-nonempty",
        action="store_true",
        help="require at least one row for each LLM ledger kind",
    )
    args = parser.parse_args(argv)
    result = inspect_durable_ledger(
        database_url=args.database_url,
        require_nonempty=args.require_nonempty,
    )
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
