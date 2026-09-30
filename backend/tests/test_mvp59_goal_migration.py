"""Historical goals stay isolated until their migration facts are reconciled."""

from __future__ import annotations

import importlib.util
import os
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from scripts.backfill_mvp59_goals import main as run_backfill
from sqlalchemy.orm import Session

from app.adapters.db.base import Base
from app.adapters.db.goal_migration import (
    backfill_legacy_goal_batch,
    stale_legacy_goal_ids,
)
from app.adapters.db.models import (
    ClassroomThreadRow,
    GoalMigrationIssueRow,
    GoalSyllabusNodeRow,
    GoalSyllabusVersionRow,
    IdempotencyRecordRow,
    LearningGoal,
)


def test_upgrade_marks_historical_goals_for_review(monkeypatch: pytest.MonkeyPatch) -> None:
    migrations_dir = Path(__file__).resolve().parents[1] / "alembic/versions"
    migration_path = migrations_dir / "0017_mvp59_goal_phase.py"
    spec = importlib.util.spec_from_file_location("mvp59_goal_phase", migration_path)
    assert spec is not None and spec.loader is not None
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)

    metadata = sa.MetaData()
    goals = sa.Table(
        "learning_goal",
        metadata,
        sa.Column("id", sa.Text, primary_key=True),
        sa.Column("owner_user_id", sa.Text, nullable=False),
        sa.Column("status", sa.Text, nullable=False),
    )
    sa.Table(
        "classroom_thread",
        metadata,
        sa.Column("goal_id", sa.Text, primary_key=True),
    )
    deletions = sa.Table(
        "goal_deletion_request",
        metadata,
        sa.Column("request_id", sa.Text, primary_key=True),
        sa.Column("goal_id", sa.Text, nullable=False),
        sa.Column("owner_user_id", sa.Text, nullable=False),
        sa.Column("status", sa.Text, nullable=False),
    )
    engine = sa.create_engine("sqlite://")
    metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(
            goals.insert(),
            [
                {"id": "pending", "owner_user_id": "owner", "status": "diagnosing"},
                {"id": "complete", "owner_user_id": "owner", "status": "completed"},
                {"id": "paused", "owner_user_id": "owner", "status": "paused"},
            ],
        )
        connection.execute(
            deletions.insert(),
            {
                "request_id": "old_delete",
                "goal_id": "gone",
                "owner_user_id": "owner",
                "status": "deleted",
            },
        )
        monkeypatch.setattr(migration, "op", Operations(MigrationContext.configure(connection)))
        migration.upgrade()
        historical = [
            tuple(row)
            for row in connection.execute(
                sa.text("SELECT id, goal_phase, migration_status FROM learning_goal ORDER BY id")
            )
        ]
        assert historical == [
            ("complete", "completed", "review_required"),
            ("paused", "studying", "review_required"),
            ("pending", "pending_confirmation", "review_required"),
        ]
        issues = [
            tuple(row)
            for row in connection.execute(
                sa.text(
                    "SELECT goal_id, code, disposition FROM goal_migration_issue "
                    "ORDER BY goal_id, code"
                )
            )
        ]
        assert issues == [
            ("complete", "HISTORICAL_GOAL_NOT_RECONCILED", "open"),
            ("complete", "LEGACY_COMPLETION_UNVERIFIED", "open"),
            ("gone", "LEGACY_PERMANENT_DELETE_TOMBSTONE", "open"),
            ("paused", "HISTORICAL_GOAL_NOT_RECONCILED", "open"),
            ("paused", "PAUSED_WITHOUT_CLASSROOM_THREAD", "open"),
            ("pending", "HISTORICAL_GOAL_NOT_RECONCILED", "open"),
            ("pending", "QUOTA_RECONCILIATION_REQUIRED", "open"),
            ("pending", "TOPIC_SOURCE_UNVERIFIED", "open"),
        ]
        connection.execute(
            sa.text(
                "INSERT INTO learning_goal (id, owner_user_id, status) "
                "VALUES ('new', 'owner', 'diagnosing')"
            )
        )
        assert (
            connection.scalar(
                sa.text("SELECT migration_status FROM learning_goal WHERE id = 'new'")
            )
            == "review_required"
        )
        connection.execute(
            sa.text(
                "INSERT INTO learning_goal (id, owner_user_id, status, migration_status) "
                "VALUES ('new_app', 'owner', 'diagnosing', 'ready')"
            )
        )
        assert (
            connection.scalar(
                sa.text("SELECT migration_status FROM learning_goal WHERE id = 'new_app'")
            )
            == "ready"
        )


def test_backfill_keeps_legacy_outline_immutable_and_goal_restricted() -> None:
    engine = sa.create_engine("sqlite://")
    with engine.connect() as connection:
        connection.exec_driver_sql("PRAGMA foreign_keys=ON")
    Base.metadata.create_all(engine)
    draft = {
        "schema_version": "SyllabusDraftV1",
        "title": "Learn APIs",
        "version": 1,
        "nodes": [{"node_id": "intro", "order": 1, "title": "Introduction"}],
    }
    with Session(engine) as session:
        session.add(
            LearningGoal(
                id="legacy",
                owner_user_id="owner",
                raw_text="Learn APIs",
                status="active",
                course_version_id="personal:legacy:1",
                plan_json={"draft": draft, "plan_version": 1},
                migration_status="review_required",
                parsed_fields={},
            )
        )
        session.add(
            ClassroomThreadRow(
                id="legacy_thread",
                goal_id="legacy",
                owner_user_id="owner",
                course_version_id="personal:legacy:1",
                phase="teaching",
                current_node_id="intro",
            )
        )
        session.commit()
        assert backfill_legacy_goal_batch(session, limit=10).processed == 1
        session.commit()
        snapshot = session.get(GoalSyllabusVersionRow, ("legacy", 1))
        assert snapshot is not None
        assert snapshot.payload["legacy_schema"] is True
        assert "knowledge_points" not in snapshot.payload["nodes"][0]
        assert session.get(GoalSyllabusNodeRow, ("legacy", 1, "intro")) is not None
        goal = session.get(LearningGoal, "legacy")
        assert goal is not None
        assert goal.confirmed_version == goal.current_draft_version == 1
        assert goal.goal_phase == "studying"
        assert goal.classroom_thread_id == "legacy_thread"
        assert goal.classroom_started_at is not None
        assert goal.migration_status == "review_required"
        assert stale_legacy_goal_ids(session) == []
        goal.raw_text = "Changed after checkpoint"
        session.commit()
        assert stale_legacy_goal_ids(session) == ["legacy"]
        backfill_legacy_goal_batch(session)
        session.commit()
        assert stale_legacy_goal_ids(session) == []
        assert backfill_legacy_goal_batch(session, limit=10).processed == 1
        session.commit()
        assert session.scalar(sa.select(sa.func.count()).select_from(GoalSyllabusVersionRow)) == 1
        assert session.scalar(sa.select(sa.func.count()).select_from(GoalSyllabusNodeRow)) == 1
        goal.plan_json = {
            "draft": {**draft, "title": "Changed without version increment"},
            "plan_version": 1,
        }
        session.commit()
        backfill_legacy_goal_batch(session, limit=10)
        session.commit()
        assert snapshot.payload["title"] == "Learn APIs"
        assert session.get(GoalMigrationIssueRow, ("legacy", "LEGACY_VERSION_MUTATED")) is not None


def test_checkpoint_uses_post_flush_goal_timestamp() -> None:
    engine = sa.create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(
            LearningGoal(
                id="old_timestamp",
                owner_user_id="owner",
                raw_text="Learn APIs",
                status="active",
                migration_status="review_required",
                parsed_fields={},
                updated_at=datetime(2020, 1, 1, tzinfo=UTC),
            )
        )
        session.commit()
        assert backfill_legacy_goal_batch(session).processed == 1
        session.commit()
        goal = session.get(LearningGoal, "old_timestamp")
        assert goal is not None
        assert goal.updated_at.year > 2020
        assert stale_legacy_goal_ids(session) == []


def test_frozen_verification_detects_new_legacy_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    database_path = tmp_path / "legacy-goals.sqlite"
    database_url = f"sqlite:///{database_path}"
    engine = sa.create_engine(database_url)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(
            LearningGoal(
                id="frozen",
                owner_user_id="owner",
                raw_text="Learn APIs",
                status="diagnosing",
                migration_status="review_required",
                parsed_fields={},
            )
        )
        session.commit()
    report_path = tmp_path / "migration-report.jsonl"
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setattr(
        "sys.argv",
        ["backfill_mvp59_goals.py", "--report-path", str(report_path)],
    )
    run_backfill()
    assert '"stale_goal_count": 0' in capsys.readouterr().out

    monkeypatch.setattr(
        "sys.argv",
        [
            "backfill_mvp59_goals.py",
            "--report-path",
            str(report_path),
            "--verify-frozen",
        ],
    )
    run_backfill()
    assert '"mode": "verify_frozen"' in capsys.readouterr().out
    with Session(engine) as session:
        goal = session.get(LearningGoal, "frozen")
        assert goal is not None
        goal.raw_text = "Changed after freeze"
        session.commit()
    with pytest.raises(SystemExit) as failure:
        run_backfill()
    assert failure.value.code == 2
    assert '"stale_goal_count": 1' in capsys.readouterr().out
    assert "BACKFILL_SOURCE_CHANGED" in report_path.read_text(encoding="utf-8")


@pytest.mark.skipif(
    not os.environ.get("LA_TEST_DATABASE_URL"),
    reason="LA_TEST_DATABASE_URL is required for the PostgreSQL migration check",
)
def test_backfill_postgres_orders_version_before_node() -> None:
    engine = sa.create_engine(os.environ["LA_TEST_DATABASE_URL"])
    Base.metadata.create_all(engine)
    goal_id = f"zzzz_mvp59_fk_{uuid.uuid4().hex}"
    draft = {
        "version": 1,
        "nodes": [{"node_id": "intro", "order": 1, "title": "Introduction"}],
    }
    with Session(engine) as session:
        session.add(
            LearningGoal(
                id=goal_id,
                owner_user_id="migration_test_owner",
                raw_text="Learn APIs",
                status="active",
                goal_phase="pending_confirmation",
                course_version_id=f"personal:{goal_id}:1",
                plan_json={"draft": draft, "plan_version": 1},
                migration_status="review_required",
                parsed_fields={},
                updated_at=datetime(2020, 1, 1, tzinfo=UTC),
            )
        )
        session.flush()
        batch = backfill_legacy_goal_batch(
            session, after_goal_id="zzzz_mvp59_fk_", limit=1
        )
        assert batch.processed == 1
        assert session.get(GoalSyllabusVersionRow, (goal_id, 1)) is not None
        assert session.get(GoalSyllabusNodeRow, (goal_id, 1, "intro")) is not None
        assert stale_legacy_goal_ids(session) == []
        session.rollback()


def test_backfill_records_quota_sources_without_releasing_pending_goal() -> None:
    engine = sa.create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(
            LearningGoal(
                id="pending",
                owner_user_id="owner",
                raw_text="Learn APIs",
                status="diagnosing",
                diagnostic_json={"counted_answers": 3},
                plan_json={"optimize_rounds": 1},
                migration_status="review_required",
                parsed_fields={},
            )
        )
        session.add(
            IdempotencyRecordRow(
                owner_user_id="owner",
                operation="legacy.answer",
                key="client-key",
                request_hash="hash",
                route="POST /goals/{goal_id}/diagnostic/answers",
                resource_id="pending",
                response_status=200,
            )
        )
        for operation, route, response_status in (
            ("legacy.create", "POST /goals", 201),
            ("legacy.clarify", "POST /goals/{goal_id}/clarify", 200),
            ("legacy.abandon", "POST /goals/{goal_id}/plan/abandon", 200),
        ):
            session.add(
                IdempotencyRecordRow(
                    owner_user_id="owner",
                    operation=operation,
                    key=operation,
                    request_hash="hash",
                    route=route,
                    resource_id="pending",
                    response_status=response_status,
                )
            )
        session.commit()
        backfill_legacy_goal_batch(session)
        session.commit()
        issue = session.get(GoalMigrationIssueRow, ("pending", "QUOTA_RECONCILIATION_REQUIRED"))
        assert issue is not None
        assert issue.details["opening_source_count"] == 1
        assert issue.details["clarify_source_count"] == 1
        assert issue.details["answer_source_count"] == 1
        assert issue.details["regeneration_source_count"] == 1
        assert issue.details["abandon_source_count"] == 1
        assert issue.details["retry_source_count"] == 0
        assert issue.details["candidate_clarification_count"] == 3
        assert issue.details["candidate_adjustment_count"] == 1
        assert issue.details["count_sources_consistent"] is False
        assert issue.details["diagnostic_count_difference"] == 1
        assert issue.details["answer_count_difference"] == 1
        assert issue.details["adjustment_count_difference"] == 1
        assert "client-key" not in str(issue.details)
        goal = session.get(LearningGoal, "pending")
        assert goal is not None
        assert goal.migration_status == "review_required"
        assert stale_legacy_goal_ids(session) == []
        source = session.get(
            IdempotencyRecordRow, ("owner", "legacy.answer", "client-key")
        )
        assert source is not None
        source.request_hash = "changed-after-checkpoint"
        session.commit()
        assert stale_legacy_goal_ids(session) == ["pending"]
        backfill_legacy_goal_batch(session)
        session.commit()
        assert stale_legacy_goal_ids(session) == []
        session.add(
            IdempotencyRecordRow(
                owner_user_id="owner",
                operation="late.clarify",
                key="late-key",
                request_hash="hash",
                route="POST /goals/{goal_id}/clarify",
                resource_id="pending",
                response_status=200,
            )
        )
        session.commit()
        assert stale_legacy_goal_ids(session) == ["pending"]


def test_backfill_reports_consistent_count_candidate_without_promoting_goal() -> None:
    engine = sa.create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(
            LearningGoal(
                id="candidate",
                owner_user_id="owner",
                raw_text="Learn APIs",
                status="diagnosing",
                diagnostic_json={"counted_answers": 2},
                plan_json={"optimize_rounds": 0},
                migration_status="review_required",
                parsed_fields={},
            )
        )
        for operation, route, response_status in (
            ("legacy.create", "POST /goals", 201),
            ("legacy.answer", "POST /goals/{goal_id}/diagnostic/answers", 200),
        ):
            session.add(
                IdempotencyRecordRow(
                    owner_user_id="owner",
                    operation=operation,
                    key=operation,
                    request_hash="hash",
                    route=route,
                    resource_id="candidate",
                    response_status=response_status,
                )
            )
        session.commit()
        backfill_legacy_goal_batch(session)
        session.commit()
        issue = session.get(GoalMigrationIssueRow, ("candidate", "QUOTA_RECONCILIATION_REQUIRED"))
        assert issue is not None
        assert issue.details["candidate_clarification_count"] == 2
        assert issue.details["candidate_adjustment_count"] == 0
        assert issue.details["count_sources_consistent"] is True
        goal = session.get(LearningGoal, "candidate")
        assert goal is not None
        assert goal.migration_status == "review_required"


def test_backfill_never_confirms_outline_with_invalid_node_references() -> None:
    engine = sa.create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(
            LearningGoal(
                id="invalid",
                owner_user_id="owner",
                raw_text="Learn APIs",
                status="active",
                course_version_id="personal:invalid:1",
                plan_json={
                    "plan_version": 1,
                    "draft": {
                        "version": 1,
                        "nodes": [{"node_id": "one", "order": 2}],
                    },
                },
                migration_status="review_required",
                parsed_fields={},
            )
        )
        session.commit()
        backfill_legacy_goal_batch(session)
        session.commit()
        goal = session.get(LearningGoal, "invalid")
        assert goal is not None
        assert goal.confirmed_version is None
        assert session.get(GoalMigrationIssueRow, ("invalid", "LEGACY_NODES_INVALID")) is not None
