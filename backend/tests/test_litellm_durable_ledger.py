from __future__ import annotations

from pathlib import Path
from typing import Any, cast

from scripts.check_litellm_durable_ledger import inspect_durable_ledger

from app.adapters.db.engine import reset_engine_for_tests
from app.adapters.db.models import DurableRecord


def test_durable_ledger_check_fails_without_database_url() -> None:
    result = inspect_durable_ledger(database_url="")

    assert result["ready"] is False
    assert result["database"]["reason"] == "DATABASE_URL_missing"


def test_durable_ledger_check_queries_all_kinds(tmp_path: Path) -> None:
    from app.adapters.db.engine import init_engine

    engine = init_engine(f"sqlite:///{tmp_path / 'ledger.db'}")
    assert engine is not None
    cast(Any, DurableRecord.__table__).create(engine)
    try:
        result = inspect_durable_ledger(
            database_url=f"sqlite:///{tmp_path / 'ledger.db'}",
        )
    finally:
        reset_engine_for_tests()

    assert result["ready"] is True
    assert result["database"]["status"] == "ok"
    assert result["counts"] == {"capability": 0, "attempt": 0, "budget": 0}
    assert set(result["queried_kinds"]) == {"capability", "attempt", "budget"}


def test_durable_ledger_check_can_require_rows(tmp_path: Path) -> None:
    from app.adapters.db.engine import init_engine

    database_url = f"sqlite:///{tmp_path / 'ledger.db'}"
    engine = init_engine(database_url)
    assert engine is not None
    cast(Any, DurableRecord.__table__).create(engine)
    try:
        result = inspect_durable_ledger(
            database_url=database_url,
            require_nonempty=True,
        )
    finally:
        reset_engine_for_tests()

    assert result["ready"] is False
    assert result["reason"] == "one_or_more_ledger_kinds_empty"
