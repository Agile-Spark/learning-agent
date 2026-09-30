"""Non-superuser RLS proof, against an already migrated isolated database."""

from __future__ import annotations

import os
import uuid

import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.adapters.db.models import DurableRecord
from app.adapters.db.owner_scope import bind_session_owner, owner_scope

pytestmark = pytest.mark.skipif(
    not os.environ.get("LA_TEST_DATABASE_URL") or not os.environ.get("LA_TEST_RLS_ROLE"),
    reason="LA_TEST_DATABASE_URL and non-bypass LA_TEST_RLS_ROLE are required",
)


def test_force_rls_owner_scope_and_public_claim_denied() -> None:
    engine = sa.create_engine(os.environ["LA_TEST_DATABASE_URL"])
    role = os.environ["LA_TEST_RLS_ROLE"]
    quoted_role = engine.dialect.identifier_preparer.quote(role)
    ids = [f"rls_{uuid.uuid4().hex}" for _ in range(2)]
    try:
        with engine.begin() as admin:
            for doc_id, owner in zip(ids, ("owner-a", "owner-b"), strict=True):
                admin.execute(
                    sa.text("SELECT set_config('app.user_id', :owner, true)"), {"owner": owner}
                )
                admin.execute(
                    sa.text(
                        "INSERT INTO durable_record (kind, doc_id, owner_user_id, payload) "
                        "VALUES ('rls_test', :id, :owner, '{}')"
                    ),
                    {"id": doc_id, "owner": owner},
                )
        with engine.connect() as conn:
            conn.execute(sa.text(f"SET ROLE {quoted_role}"))
            conn.commit()
            assert conn.scalar(
                sa.text(
                    "SELECT rolsuper OR rolbypassrls "
                    "FROM pg_roles WHERE rolname = current_user"
                )
            ) is False, "RLS proof requires a non-bypass role"
            conn.commit()
            with Session(bind=conn) as session:
                with owner_scope("owner-a"), session.begin():
                    bind_session_owner(session)
                    actual = session.scalars(
                        sa.select(DurableRecord.doc_id).where(DurableRecord.doc_id.in_(ids))
                    ).all()
                    assert actual == [ids[0]]
                    result = session.execute(
                        sa.update(DurableRecord)
                        .where(DurableRecord.doc_id == ids[1])
                        .values(payload={"cross_owner": True})
                    )
                    assert getattr(result, "rowcount", None) == 0
                    with pytest.raises(sa.exc.DBAPIError), session.begin_nested():
                        session.execute(
                            sa.update(DurableRecord)
                            .where(DurableRecord.doc_id == ids[0])
                            .values(owner_user_id="owner-b")
                        )
                with session.begin():
                    assert session.scalar(
                        sa.text("SELECT nullif(current_setting('app.user_id', true), '')")
                    ) is None
                    assert session.scalars(
                        sa.select(DurableRecord.doc_id).where(DurableRecord.doc_id.in_(ids))
                    ).all() == []
                    with pytest.raises(sa.exc.DBAPIError), session.begin_nested():
                        session.execute(
                            sa.text(
                                "INSERT INTO durable_record "
                                "(kind, doc_id, owner_user_id, payload) "
                                "VALUES ('rls_test', 'empty-owner-write', 'owner-a', '{}')"
                            )
                        )
                    assert session.scalar(
                        sa.text(
                            "SELECT has_function_privilege(current_user, "
                            "'claim_goal_conversation_run(text,integer)', 'EXECUTE')"
                        )
                    ) is False
                conn.execute(sa.text("RESET ROLE"))
                conn.commit()
    finally:
        with engine.begin() as admin:
            for doc_id, owner in zip(ids, ("owner-a", "owner-b"), strict=True):
                admin.execute(
                    sa.text("SELECT set_config('app.user_id', :owner, true)"), {"owner": owner}
                )
                admin.execute(
                    sa.text("DELETE FROM durable_record WHERE doc_id=:id"), {"id": doc_id}
                )
        engine.dispose()


def test_snapshot_budget_counts_hidden_owner_and_cleans_expired_rows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.adapters.db.engine import OwnerSession
    from app.application import goal_listing
    from app.core.config import get_settings
    from app.core.errors import AppError

    engine = sa.create_engine(os.environ["LA_TEST_DATABASE_URL"])
    role = engine.dialect.identifier_preparer.quote(os.environ["LA_TEST_RLS_ROLE"])
    doc_id = f"snapshot_{uuid.uuid4().hex}"
    owner_a, owner_b = f"a_{doc_id}", f"b_{doc_id}"
    try:
        # All fixtures and grants are rolled back, including successful page writes.
        with engine.connect() as conn:
            transaction = conn.begin()
            try:
                conn.execute(
                    sa.text(
                        "GRANT EXECUTE ON FUNCTION goal_snapshot_global_usage() TO "
                        f"{role}"
                    )
                )
                conn.execute(sa.insert(DurableRecord).values(
                    kind="goal_list_snapshot", doc_id=doc_id, owner_user_id=owner_b,
                    payload={"owner": owner_b, "bytes": 950, "expires_at": 9999999999},
                ))
                conn.execute(sa.text(f"SET LOCAL ROLE {role}"))
                factory = sa.orm.sessionmaker(
                    bind=conn, class_=OwnerSession, join_transaction_mode="create_savepoint"
                )
                monkeypatch.setattr(goal_listing, "get_session_factory", lambda: factory)
                settings = get_settings().model_copy(
                    update={"goal_snapshot_global_bytes_limit": 1000}
                )
                monkeypatch.setattr(goal_listing, "get_settings", lambda: settings)
                with owner_scope(owner_a):
                    with factory.begin() as session:
                        assert session.get(DurableRecord, ("goal_list_snapshot", doc_id)) is None
                        assert session.scalar(sa.text("SELECT goal_snapshot_global_usage()")) >= 950
                    with pytest.raises(AppError) as error:
                        goal_listing.page(
                            [], owner=owner_a, status=None, sort="updated_at", limit=1, cursor=None
                        )
                    assert error.value.code == "SNAPSHOT_CAPACITY_EXCEEDED"
                with owner_scope(owner_b), factory.begin() as session:
                    row = session.get(DurableRecord, ("goal_list_snapshot", doc_id))
                    assert row is not None
                    row.payload = {**row.payload, "expires_at": 0}
                with owner_scope(owner_a):
                    # No other fixture snapshots are expected in this clean isolated database.
                    items, cursor = goal_listing.page(
                        [], owner=owner_a, status=None, sort="updated_at", limit=1, cursor=None
                    )
                    assert items == [] and cursor is None
                with owner_scope(owner_b), factory.begin() as session:
                    assert session.get(DurableRecord, ("goal_list_snapshot", doc_id)) is None
            finally:
                transaction.rollback()
    finally:
        engine.dispose()
