from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.adapters.db.base import Base
from app.adapters.db.goal_migration import _save_checkpoint, _source_hash
from app.adapters.db.goal_reconciliation import reconcile_goal
from app.adapters.db.models import LearningGoal


def test_reconcile_requires_evidence_and_unlocks(tmp_path: Path) -> None:
    factory = sessionmaker(
        bind=create_engine(f"sqlite:///{tmp_path / 'r.sqlite'}"), autoflush=False
    )
    Base.metadata.create_all(factory.kw["bind"])
    with factory.begin() as s:
        g = LearningGoal(
            id="g",
            owner_user_id="u",
            raw_text="x",
            status="active",
            goal_phase="confirmed",
            migration_status="review_required",
            parsed_fields={},
        )
        s.add(g)
        s.flush()
        _save_checkpoint(s, g, None)
        source_hash = _source_hash(s, g, None)
    with factory.begin() as s:
        result = reconcile_goal(
            s,
            goal_id="g",
            owner_user_id="u",
            auditor="a",
            basis="evidence",
            counts={"clarification_count": 2, "adjustment_count": 1, "topic_completion_count": 1},
            expected_source_hash=source_hash,
            topic={
                "assessment": "known",
                "name": "x",
                "source_snippet": "x",
                "source_turn_id": "raw_text",
                "extractor_version": "topic_completion_v1",
            },
        )
        assert result.status == "ready"
    with factory() as s:
        goal = s.get(LearningGoal, "g")
        assert goal is not None
        assert goal.migration_status == "ready"
