"""Enable fail-closed owner RLS for MVP-5.9 goal data.

The API/worker roles must be ordinary non-BYPASSRLS roles.  A deliberately
narrow SECURITY DEFINER claim function is granted only when the deployment has
created the dedicated ``learningagent_goal_worker`` role.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
from sqlalchemy import text

revision: str = "0018_mvp59_owner_rls"
down_revision: str | None = "0017_mvp59_goal_phase"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OWNER_TABLES = (
    "learning_goal",
    "goal_deletion_request",
    "durable_record",
    "goal_syllabus_version",
    "goal_syllabus_node",
    "goal_conversation_state",
    "goal_conversation_turn",
    "goal_conversation_run",
    "goal_migration_issue",
    "goal_migration_checkpoint",
)


def _is_postgres() -> bool:
    bind = op.get_bind()
    return bind.dialect.name == "postgresql"


def upgrade() -> None:
    # SQLite migration tests exercise the schema shape only; PostgreSQL RLS is
    # intentionally a no-op there because its syntax has no SQLite equivalent.
    if not _is_postgres():
        return
    for table in _OWNER_TABLES:
        op.execute(text(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"))
        op.execute(text(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY"))
        policy = f"{table}_owner_isolation"
        op.execute(text(f"DROP POLICY IF EXISTS {policy} ON {table}"))
        op.execute(
            text(
                f"CREATE POLICY {policy} ON {table} "
                "USING (owner_user_id = NULLIF(current_setting('app.user_id', true), '')) "
                "WITH CHECK (owner_user_id = NULLIF(current_setting('app.user_id', true), ''))"
            )
        )

    # Claiming is the only cross-owner worker operation.  The function checks
    # the run/goal owner relationship and all lifecycle/fencing predicates in
    # one row-locking statement; it exposes no arbitrary SELECT/UPDATE path.
    op.execute(
        text(
            """
            CREATE OR REPLACE FUNCTION claim_goal_conversation_run(
                p_worker_id text, p_lease_seconds integer
            ) RETURNS TABLE(
                run_id text, goal_id text, owner_user_id text, turn_id text,
                kind text, fencing_version integer, lease_token text
            ) LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
            DECLARE
                v_now timestamptz := clock_timestamp();
            BEGIN
                IF p_worker_id IS NULL OR btrim(p_worker_id) = '' THEN
                    RETURN;
                END IF;
                RETURN QUERY
                WITH candidate AS (
                    SELECT r.run_id
                    FROM public.goal_conversation_run r
                    JOIN public.learning_goal g ON g.id = r.goal_id
                    WHERE (r.status = 'pending'
                           OR (r.status = 'running' AND r.lease_expires_at <= v_now))
                      AND r.owner_user_id = g.owner_user_id
                      AND g.lifecycle_status = 'active'
                      AND g.goal_phase = 'pending_confirmation'
                      AND g.migration_status = 'ready'
                      AND g.fencing_version = r.fencing_version
                    ORDER BY r.accepted_at, r.run_id
                    FOR UPDATE OF r, g SKIP LOCKED
                    LIMIT 1
                ), changed AS (
                    UPDATE public.goal_conversation_run r
                    SET status = 'running', lease_owner = p_worker_id,
                        lease_token = md5(random()::text || v_now::text || r.run_id),
                        lease_expires_at = v_now + make_interval(
                            secs => least(greatest(coalesce(p_lease_seconds, 240), 1), 900)
                        )
                    FROM candidate c
                    WHERE r.run_id = c.run_id
                    RETURNING r.run_id, r.goal_id, r.owner_user_id, r.turn_id,
                              r.kind, r.fencing_version, r.lease_token
                )
                SELECT * FROM changed;
            END;
            $$
            """
        )
    )
    op.execute(
        text("REVOKE ALL ON FUNCTION claim_goal_conversation_run(text, integer) FROM PUBLIC")
    )
    op.execute(
        text(
            """
            DO $$
            BEGIN
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'learningagent_goal_worker') THEN
                    GRANT EXECUTE ON FUNCTION claim_goal_conversation_run(text, integer)
                        TO learningagent_goal_worker;
                END IF;
            END $$;
            """
        )
    )

    # A global budget must count other owners, without exposing their snapshot
    # IDs, cursor secrets, or payloads. Cleanup has the same narrow kind boundary.
    op.execute(
        text(
            """
            CREATE OR REPLACE FUNCTION goal_snapshot_global_usage()
            RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER
            SET search_path = pg_catalog, public AS $$
            DECLARE
                v_now numeric := extract(epoch FROM clock_timestamp());
                v_bytes bigint;
            BEGIN
                IF nullif(current_setting('app.user_id', true), '') IS NULL THEN
                    RAISE EXCEPTION 'owner scope required' USING ERRCODE = '42501';
                END IF;
                PERFORM pg_advisory_xact_lock(595901);
                WITH expired AS (
                    SELECT kind, doc_id FROM public.durable_record
                    WHERE kind = 'goal_list_snapshot'
                      AND (payload->>'expires_at')::numeric <= v_now
                    ORDER BY doc_id LIMIT 1000 FOR UPDATE SKIP LOCKED
                )
                DELETE FROM public.durable_record d USING expired e
                WHERE d.kind = e.kind AND d.doc_id = e.doc_id;
                SELECT coalesce(sum(greatest((payload->>'bytes')::bigint, 0)), 0)
                INTO v_bytes FROM public.durable_record
                WHERE kind = 'goal_list_snapshot'
                  AND (payload->>'expires_at')::numeric > v_now;
                RETURN v_bytes;
            END;
            $$
            """
        )
    )
    op.execute(text("REVOKE ALL ON FUNCTION goal_snapshot_global_usage() FROM PUBLIC"))
    op.execute(
        text(
            """
            DO $$ BEGIN
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'learningagent_api') THEN
                    GRANT EXECUTE ON FUNCTION goal_snapshot_global_usage() TO learningagent_api;
                END IF;
            END $$;
            """
        )
    )


def downgrade() -> None:
    if not _is_postgres():
        return
    op.execute(text("DROP FUNCTION IF EXISTS goal_snapshot_global_usage()"))
    op.execute(
        text("REVOKE ALL ON FUNCTION claim_goal_conversation_run(text, integer) FROM PUBLIC")
    )
    op.execute(text("DROP FUNCTION IF EXISTS claim_goal_conversation_run(text, integer)"))
    for table in reversed(_OWNER_TABLES):
        op.execute(text(f"DROP POLICY IF EXISTS {table}_owner_isolation ON {table}"))
        op.execute(text(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY"))
        op.execute(text(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY"))
