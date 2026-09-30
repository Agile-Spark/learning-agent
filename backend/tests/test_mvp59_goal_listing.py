"""Stable Goal paging cannot drift or cross owner/filter boundaries."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.adapters.db.base import Base
from app.adapters.db.models import DurableRecord
from app.application import goal_listing
from app.core.config import get_settings
from app.core.errors import AppError
from app.domain.goal.models import GoalEntity
from app.domain.goal.status import GoalPhase, GoalStatus


def _goals() -> list[GoalEntity]:
    now = datetime.now(UTC)
    return [
        GoalEntity(
            id=f"g{i}",
            owner_user_id="owner",
            raw_text="learn",
            status=GoalStatus.active,
            goal_phase=GoalPhase.confirmed,
            created_at=now,
            updated_at=now - timedelta(seconds=i),
        )
        for i in range(5)
    ]


@pytest.fixture
def snapshot_db(monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine)
    monkeypatch.setattr(goal_listing, "get_session_factory", lambda: factory)
    yield factory
    engine.dispose()


def test_snapshot_order_survives_updated_sort_values(snapshot_db: Any) -> None:
    goals = _goals()
    first, cursor = goal_listing.page(
        goals, owner="owner", status=None, sort="updated_at", limit=2, cursor=None
    )
    assert [g.id for g in first] == ["g0", "g1"]
    goals[4].updated_at = datetime.now(UTC) + timedelta(days=1)
    second, cursor2 = goal_listing.page(
        goals, owner="owner", status=None, sort="updated_at", limit=2, cursor=cursor
    )
    assert [g.id for g in second] == ["g2", "g3"]
    last, cursor3 = goal_listing.page(
        goals, owner="owner", status=None, sort="updated_at", limit=2, cursor=cursor2
    )
    assert [g.id for g in last] == ["g4"]
    assert cursor3 is None


def test_cursor_bound_to_owner_query_and_signature(snapshot_db: Any) -> None:
    goals = _goals()
    _, cursor = goal_listing.page(
        goals, owner="owner", status=None, sort="updated_at", limit=1, cursor=None
    )
    assert cursor is not None
    for owner, status, sort, token in [
        ("other", None, "updated_at", cursor),
        ("owner", "confirmed", "updated_at", cursor),
        ("owner", None, "progress", cursor),
        ("owner", None, "updated_at", cursor + "x"),
    ]:
        with pytest.raises(AppError) as error:
            goal_listing.page(goals, owner=owner, status=status, sort=sort, limit=1, cursor=token)
        assert error.value.code == "CURSOR_EXPIRED"


def test_owner_eviction_and_capacity_fail_closed(
    snapshot_db: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    goals = _goals()
    _, cursor = goal_listing.page(
        goals, owner="owner", status=None, sort="updated_at", limit=1, cursor=None
    )
    goal_listing.page(goals, owner="owner", status=None, sort="created_at", limit=1, cursor=None)
    goal_listing.page(goals, owner="owner", status=None, sort="progress", limit=1, cursor=None)
    with pytest.raises(AppError, match="Reload"):
        goal_listing.page(
            goals, owner="owner", status=None, sort="updated_at", limit=1, cursor=cursor
        )
    settings = get_settings().model_copy(update={"goal_snapshot_row_limit": 1})
    monkeypatch.setattr(goal_listing, "get_settings", lambda: settings)
    with pytest.raises(AppError) as error:
        goal_listing.page(
            goals, owner="owner", status=None, sort="updated_at", limit=1, cursor=None
        )
    assert error.value.code == "SNAPSHOT_CAPACITY_EXCEEDED"
    with snapshot_db() as session:
        assert len(session.scalars(select(DurableRecord)).all()) == 2


def test_public_phase_filter_and_tie_id_order(snapshot_db: Any) -> None:
    goals = _goals()
    goals[0].goal_phase = GoalPhase.deleted
    items, _ = goal_listing.page(
        goals, owner="owner", status="deleted", sort="created_at", limit=20, cursor=None
    )
    assert [g.id for g in items] == ["g0"]
    items, _ = goal_listing.page(
        list(reversed(goals)), owner="owner", status=None, sort="created_at", limit=20, cursor=None
    )
    assert [g.id for g in items] == ["g0", "g1", "g2", "g3", "g4"]


def test_global_budget_counts_other_owners_and_expiration_releases_capacity(
    snapshot_db: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = get_settings().model_copy(update={"goal_snapshot_global_bytes_limit": 1000})
    monkeypatch.setattr(goal_listing, "get_settings", lambda: settings)
    with snapshot_db.begin() as session:
        session.add(DurableRecord(
            kind="goal_list_snapshot", doc_id="other-owner", owner_user_id="other",
            payload={"owner": "other", "bytes": 950, "expires_at": 9999999999},
        ))
    with pytest.raises(AppError) as error:
        goal_listing.page(
            _goals(), owner="owner", status=None, sort="updated_at", limit=1, cursor=None
        )
    assert error.value.code == "SNAPSHOT_CAPACITY_EXCEEDED"
    assert error.value.status_code == 429
    with snapshot_db.begin() as session:
        row = session.get(DurableRecord, ("goal_list_snapshot", "other-owner"))
        assert row is not None
        row.payload = {**row.payload, "expires_at": 0}
    items, _ = goal_listing.page(
        _goals(), owner="owner", status=None, sort="updated_at", limit=1, cursor=None
    )
    assert [g.id for g in items] == ["g0"]
    with snapshot_db() as session:
        assert session.get(DurableRecord, ("goal_list_snapshot", "other-owner")) is None
