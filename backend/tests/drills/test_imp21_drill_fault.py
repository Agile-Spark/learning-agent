"""IMP-21c · LA_DRILL_FAULT MAP-06 取值接线（F1-b／SEC-3 · H2）。

负向：≠ YZ／Compose 真机／DRILL 全表绿；禁与 ckpt_write／worker_crash／F2 Redis 混勾。
归档 ≠ 执行；合法迟到 ≠ fencing 晚写通过。
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.core.drill_fault import (
    drill_id_for_scene,
    force_tool_unknown_after_dispatch_if_active,
    get_effective_drill_fault_mode,
    is_late_tool_result_fault_active,
    is_tool_unknown_fault_active,
    mark_late_tool_result_archive_if_active,
    reset_drill_fault_for_tests,
    set_drill_fault_mode_for_tests,
)
from app.core.errors import AppError
from app.modules.classroom.contracts import (
    AcceptRunCommand,
    AcceptRunResult,
    CreateThreadCommand,
)
from app.modules.classroom.public import ClassroomV2Facade, reset_classroom_v2_facade
from app.runtime.contracts import ExecutionGrant
from app.runtime.execution.lease import LeaseClaim


@pytest.fixture(autouse=True)
def _reset_drill() -> Iterator[None]:
    reset_drill_fault_for_tests()
    reset_classroom_v2_facade()
    get_settings.cache_clear()
    yield
    reset_drill_fault_for_tests()
    reset_classroom_v2_facade()
    get_settings.cache_clear()


def _settings(**kwargs: object) -> Settings:
    defaults: dict[str, object] = {
        "app_env": "test",
        "persistence_strict": False,
        "model_gateway_mode": "fake",
        "sandbox_backend": "mock",
        "la_drill_redis_fault": "off",
        "la_drill_fault": "off",
    }
    defaults.update(kwargs)
    get_settings.cache_clear()
    return Settings(**defaults)  # type: ignore[arg-type]


def _started_run(
    *,
    owner: str = "usr_m06",
    thread_id: str = "cth_m06",
    idem: str = "idem-m06",
) -> tuple[ClassroomV2Facade, AcceptRunResult, LeaseClaim]:
    facade = reset_classroom_v2_facade()
    thread = facade.create_thread(
        owner_user_id=owner,
        command=CreateThreadCommand(goal_id="g1", curriculum_version="cv1"),
        thread_id=thread_id,
    )
    accepted = facade.accept_run(
        owner_user_id=owner,
        thread_id=thread.thread_id,
        command=AcceptRunCommand(
            intent="user_turn",
            input={"text": "tool"},
            context_refs=[],
        ),
        idempotency_key=idem,
    )
    claim = facade.claim_run(worker_id="w_m06")
    assert claim is not None
    facade.mark_run_started(claim=claim)
    return facade, accepted, claim


def test_map06_modes_arm_in_test_env() -> None:
    for mode, checker, drill_id in (
        ("tool_unknown", is_tool_unknown_fault_active, "DRILL-F1-b"),
        ("late_tool_result", is_late_tool_result_fault_active, "DRILL-SEC-3"),
    ):
        s = _settings(la_drill_fault=mode)
        assert s.effective_drill_fault == mode
        assert checker(s) is True
        assert get_effective_drill_fault_mode(s) == mode
        assert drill_id_for_scene(mode) == drill_id  # type: ignore[arg-type]


def test_production_refuses_map06() -> None:
    for mode in ("tool_unknown", "late_tool_result"):
        with pytest.raises(ValidationError, match="LA_DRILL_FAULT"):
            _settings(
                app_env="production",
                model_gateway_mode="live",
                la_drill_fault=mode,
            )


def test_staging_ignores_map06() -> None:
    s = _settings(app_env="staging", la_drill_fault="tool_unknown")
    assert s.la_drill_fault == "off"
    assert get_effective_drill_fault_mode(s) == "off"


def test_tool_unknown_enter_reconciling_no_blind_redispatch() -> None:
    """DRILL-F1-b／MAP-06：派发后未知 → 对账中；未知窗二次 dispatch 拒。"""
    facade, accepted, claim = _started_run()
    del claim

    dispatched = facade.dispatch_tool(
        run_id=accepted.run_id,
        tool_name="sandbox_read",
        semantic_slot="explain_snapshot_v1",
    )
    assert dispatched.action.status == "dispatched"
    token = dispatched.action.execution_token

    set_drill_fault_mode_for_tests("tool_unknown")
    awaited = facade.await_tool_result(
        action_id=dispatched.action.action_id,
        external_result={"stdout": "should_be_swallowed"},
    )
    assert awaited.phase == "reconciling"
    assert awaited.result_visible is False
    assert awaited.action.status == "reconciling"
    assert awaited.action.coordinator_phase == "reconciling"
    assert awaited.run_status == "reconciling"

    run = facade.get_run(accepted.run_id)
    assert run is not None
    assert run.status == "reconciling"

    # 对账查询仍可按 token
    found = facade.query_tool_by_token(token)
    assert found is not None
    assert found.action_id == dispatched.action.action_id
    assert found.status == "reconciling"

    # 负向：未知窗二次派发同意图 slot → 拒；dispatch_count 不增为成功重派
    stats_before = facade.tool_action_stats()
    with pytest.raises(AppError) as raised:
        facade.dispatch_tool(
            run_id=accepted.run_id,
            tool_name="sandbox_read",
            semantic_slot="explain_snapshot_v1",
        )
    assert raised.value.code == "TOOL_REDISPATCH_FORBIDDEN"
    again = facade.query_tool_by_token(token)
    assert again is not None
    assert again.redispatch_count >= 1
    assert again.dispatch_count == 1
    stats_after = facade.tool_action_stats()
    # 二次调用计入 dispatch_calls，但未新建 action
    assert stats_after["actions"] == stats_before["actions"]


def test_late_tool_result_archive_only_ac_h2(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """DRILL-SEC-3／AC-H2-01～03：合法迟到仅收据；执行面拒；≠ fencing 晚写通过。"""
    del monkeypatch
    facade, accepted, claim = _started_run(
        owner="usr_sec3", thread_id="cth_sec3", idem="idem-sec3"
    )

    # 前置：原派发；attempt／fencing 可已失效（合法迟到）
    dispatched = facade.dispatch_tool(
        run_id=accepted.run_id,
        tool_name="sandbox_read",
        semantic_slot="late_slot_v1",
        attempt_no=claim.attempt_no,
    )
    # 模拟 attempt 已结束／fencing 失效：不再持有执行权
    stale_fencing = claim.fencing_token

    set_drill_fault_mode_for_tests("late_tool_result")
    stats0 = facade.tool_action_stats()

    # AC-H2-01：合法迟到 → 仅收据＋通知；fencing_late_write_passed 恒 False
    archived = facade.ingest_tool_result(
        execution_token=dispatched.action.execution_token,
        action_id=dispatched.action.action_id,
        run_id=accepted.run_id,
        result_payload={"ok": True, "note": "late_ok"},
        idempotency_key="idem-late-1",
        late=True,
    )
    assert archived.coordinator_notified is True
    assert archived.late is True
    assert archived.fencing_late_write_passed is False
    assert archived.receipt.fencing_late_write_passed is False
    assert archived.action.status == "archived"
    assert archived.action.coordinator_phase == "notified_archive"
    assert archived.action.resume_attempted is False
    assert archived.action.draft_written is False
    assert archived.action.message_committed is False
    stats1 = facade.tool_action_stats()
    assert stats1["receipt_writes"] == stats0["receipt_writes"] + 1
    assert stats1["coordinator_notices"] == stats0["coordinator_notices"] + 1

    # AC-H2-02：仅归档权时恢复旧图／草稿／Commit／再派发 → 拒
    for op in ("resume_graph", "write_draft", "commit_message", "redispatch"):
        with pytest.raises(AppError) as denied:
            facade.refuse_archive_execute(
                action_id=dispatched.action.action_id,
                op=op,
            )
        assert denied.value.code == "ARCHIVE_EXECUTE_FORBIDDEN"
        assert denied.value.details.get("gate") == "SB-08a"

    with pytest.raises(AppError) as no_grant:
        facade.require_sb08b_grant(
            grant=None,
            action_id=dispatched.action.action_id,
            attempt_active=False,
            fencing_valid=False,
        )
    assert no_grant.value.code == "EXECUTION_GRANT_REQUIRED"
    assert no_grant.value.details.get("gate") == "SB-08b"

    # 旧 fencing 执行面晚写仍拒（与合法归档正交）
    with pytest.raises(AppError) as stale:
        facade.require_sb08b_grant(
            grant=ExecutionGrant(
                run_id=accepted.run_id,
                attempt_no=claim.attempt_no,
                fencing_token=stale_fencing,
                worker_id="w_stale",
                lease_until=datetime.now(UTC),
            ),
            action_id=dispatched.action.action_id,
            attempt_active=False,
            fencing_valid=False,
        )
    assert stale.value.code in {"EXECUTION_GRANT_REQUIRED", "STALE_FENCING"}

    # 重放同幂等键 → no-op，无新收据写
    replay = facade.ingest_tool_result(
        execution_token=dispatched.action.execution_token,
        action_id=dispatched.action.action_id,
        run_id=accepted.run_id,
        result_payload={"ok": True, "note": "replay"},
        idempotency_key="idem-late-1",
        late=True,
    )
    assert replay.replayed is True
    assert facade.tool_action_stats()["receipt_writes"] == stats1["receipt_writes"]

    # 负向：伪造 token → 拒且无收据侧效
    writes_before_forge = facade.tool_action_stats()["receipt_writes"]
    with pytest.raises(AppError) as forged:
        facade.ingest_tool_result(
            execution_token="etok_forged_not_real_token_xxxx",
            action_id=dispatched.action.action_id,
            run_id=accepted.run_id,
            result_payload={"ok": False},
            idempotency_key="idem-forge",
            late=True,
        )
    assert forged.value.code == "TOOL_TOKEN_REJECT"
    assert forged.value.details.get("gate") == "SB-08a"
    assert facade.tool_action_stats()["receipt_writes"] == writes_before_forge

    # 负向：错绑 run
    with pytest.raises(AppError) as misbind:
        facade.ingest_tool_result(
            execution_token=dispatched.action.execution_token,
            action_id=dispatched.action.action_id,
            run_id="run_wrong_binding",
            result_payload={"ok": False},
            idempotency_key="idem-misbind",
            late=True,
        )
    assert misbind.value.code == "TOOL_TOKEN_REJECT"
    assert misbind.value.details.get("reason") == "run_mismatch"
    assert facade.tool_action_stats()["receipt_writes"] == writes_before_forge


def test_force_helpers_respect_override() -> None:
    set_drill_fault_mode_for_tests("tool_unknown")
    assert force_tool_unknown_after_dispatch_if_active(run_id="run_x") is True
    set_drill_fault_mode_for_tests("late_tool_result")
    assert mark_late_tool_result_archive_if_active(run_id="run_y") is True
    set_drill_fault_mode_for_tests("off")
    assert force_tool_unknown_after_dispatch_if_active(run_id="run_z") is False
    assert mark_late_tool_result_archive_if_active(run_id="run_z") is False
