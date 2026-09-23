"""IMP-17b · LA_DRILL_FAULT 第三波三取值接线（F3／F11／F12）。

负向：≠ YZ／Compose 真机／DRILL 全表绿；≠ MAP-06；与 IMP-15／16 共存。
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterator

import pytest
from pydantic import ValidationError

from app.api.v2.classroom_sse import iter_classroom_v2_sse
from app.core.config import Settings, get_settings
from app.core.drill_fault import (
    get_effective_drill_fault_mode,
    is_ckpt_incompat_fault_active,
    is_sse_disconnect_fault_active,
    is_stop_race_fault_active,
    reset_drill_fault_for_tests,
    set_drill_fault_mode_for_tests,
    set_stop_race_mid_hook_for_tests,
)
from app.core.errors import AppError
from app.entrypoints.agent_worker.classroom_drain import drain_classroom_v2_runs
from app.modules.classroom.contracts import AcceptRunCommand, CreateThreadCommand
from app.modules.classroom.ports.teach_graph import TeachGraphResult
from app.modules.classroom.public import reset_classroom_v2_facade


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


def test_third_wave_modes_arm_in_test_env() -> None:
    for mode, checker in (
        ("sse_disconnect", is_sse_disconnect_fault_active),
        ("ckpt_incompat", is_ckpt_incompat_fault_active),
        ("stop_race", is_stop_race_fault_active),
    ):
        s = _settings(la_drill_fault=mode)
        assert s.effective_drill_fault == mode
        assert checker(s) is True
        assert get_effective_drill_fault_mode(s) == mode


def test_production_refuses_third_wave() -> None:
    for mode in ("sse_disconnect", "ckpt_incompat", "stop_race"):
        with pytest.raises(ValidationError, match="LA_DRILL_FAULT"):
            _settings(
                app_env="production",
                model_gateway_mode="live",
                la_drill_fault=mode,
            )


def test_staging_ignores_third_wave() -> None:
    s = _settings(app_env="staging", la_drill_fault="sse_disconnect")
    assert s.la_drill_fault == "off"
    assert get_effective_drill_fault_mode(s) == "off"


def test_sse_disconnect_does_not_cancel_run_recoverable_via_cursor() -> None:
    """DRILL-F3／MAP-03：SSE 断流 ≠ cancel；Run 继续；snapshot＋after_seq 可恢复。"""
    facade = reset_classroom_v2_facade()
    thread = facade.create_thread(
        owner_user_id="usr_f3",
        command=CreateThreadCommand(goal_id="g1", curriculum_version="cv1"),
        thread_id="cth_f3",
    )
    accepted = facade.accept_run(
        owner_user_id="usr_f3",
        thread_id=thread.thread_id,
        command=AcceptRunCommand(
            intent="user_turn",
            input={"text": "teach"},
            context_refs=[],
        ),
        idempotency_key="idem-f3",
    )
    claim = facade.claim_run(worker_id="w_f3")
    assert claim is not None
    facade.mark_run_started(claim=claim)

    run_live = facade.get_run(accepted.run_id)
    assert run_live is not None
    assert run_live.status == "running"
    journal_before = facade.list_journal(thread.thread_id)
    assert any(e.event_type == "run.started" for e in journal_before)
    cursor_at_disconnect = max(e.seq for e in journal_before)

    set_drill_fault_mode_for_tests("sse_disconnect")

    async def _consume() -> list[str]:
        chunks: list[str] = []
        async for chunk in iter_classroom_v2_sse(
            facade,
            owner_user_id="usr_f3",
            thread_id=thread.thread_id,
            after_seq=0,
            max_live_seconds=0.01,
        ):
            chunks.append(chunk)
        return chunks

    chunks = asyncio.run(_consume())
    assert any("snapshot_hint" in c for c in chunks)
    assert any("run.started" in c or "run.accepted" in c for c in chunks)

    # 断流后 Run **未** cancel／fail
    run_after = facade.get_run(accepted.run_id)
    assert run_after is not None
    assert run_after.status == "running"
    assert run_after.status not in ("cancelled", "failed", "succeeded")

    # 重进：snapshot + after_seq 游标可恢复（进程内）
    set_drill_fault_mode_for_tests("off")
    snap = facade.get_snapshot(owner_user_id="usr_f3", thread_id=thread.thread_id)
    assert snap.active_run is not None
    assert snap.active_run.run_id == accepted.run_id
    assert snap.active_run.status == "running"
    assert snap.last_seq >= cursor_at_disconnect

    page = facade.list_journal_page(
        owner_user_id="usr_f3",
        thread_id=thread.thread_id,
        after_seq=cursor_at_disconnect,
        limit=50,
    )
    # 游标对齐：已见事件不因「重进」双写权威
    assert all(e.seq > cursor_at_disconnect for e in page.events)
    accept_count = len(
        [e for e in facade.list_journal(thread.thread_id) if e.event_type == "run.accepted"]
    )
    assert accept_count == 1

    # Worker 可继续完成（证 Run 未因断流 abort）
    result = facade.finalize_run(
        claim=claim,
        result=TeachGraphResult(
            terminal_status="succeeded",
            outcome="completed",
            original_task_completed=True,
            event_type="run.completed",
            message="after reconnect",
        ),
    )
    assert result.event_type == "run.completed"
    done = facade.get_run(accepted.run_id)
    assert done is not None
    assert done.status == "succeeded"


def test_ckpt_incompat_safe_fail_no_silent_resume() -> None:
    """DRILL-F11／MAP-10：不兼容 → 安全失败；禁静默新图解旧 State；≠ ckpt_write。"""
    facade = reset_classroom_v2_facade()
    thread = facade.create_thread(
        owner_user_id="usr_f11",
        command=CreateThreadCommand(goal_id="g1", curriculum_version="cv1"),
        thread_id="cth_f11",
    )
    accepted = facade.accept_run(
        owner_user_id="usr_f11",
        thread_id=thread.thread_id,
        command=AcceptRunCommand(
            intent="user_turn",
            input={"text": "teach"},
            context_refs=[],
        ),
        idempotency_key="idem-f11",
    )

    set_drill_fault_mode_for_tests("ckpt_incompat")
    claim = facade.claim_run(worker_id="w_f11")
    assert claim is not None
    with pytest.raises(AppError) as raised:
        facade.process_claimed_run(claim=claim, renew_before_invoke=True)
    assert raised.value.code == "DRILL_CKPT_INCOMPAT"
    assert raised.value.details.get("drill_fault_scene") == "ckpt_incompat"
    assert raised.value.details.get("drill_id") == "DRILL-F11"
    # ≠ F1-c 写失败码
    assert raised.value.code != "DRILL_CKPT_WRITE"

    # 图未成功 Commit 助手权威终态（无假恢复成功）
    journal = facade.list_journal(thread.thread_id)
    assert not any(e.event_type == "run.completed" for e in journal)
    run_mid = facade.get_run(accepted.run_id)
    assert run_mid is not None
    assert run_mid.status != "succeeded"

    # drain 路径：安全失败落 failed（明确拒绝续跑）
    facade_d = reset_classroom_v2_facade()
    facade_d.create_thread(
        owner_user_id="usr_f11d",
        command=CreateThreadCommand(goal_id="g1", curriculum_version="cv1"),
        thread_id="cth_f11d",
    )
    accepted_d = facade_d.accept_run(
        owner_user_id="usr_f11d",
        thread_id="cth_f11d",
        command=AcceptRunCommand(
            intent="user_turn",
            input={"text": "teach"},
            context_refs=[],
        ),
        idempotency_key="idem-f11d",
    )
    set_drill_fault_mode_for_tests("ckpt_incompat")
    n = drain_classroom_v2_runs(worker_id="w_f11d", max_runs=1)
    assert n == 1
    run_d = facade_d.get_run(accepted_d.run_id)
    assert run_d is not None
    assert run_d.status == "failed"
    terminal = [
        e
        for e in facade_d.list_journal("cth_f11d")
        if e.event_type in ("run.completed", "run.failed", "run.cancelled")
    ]
    assert len(terminal) == 1
    assert terminal[0].event_type == "run.failed"
    assert terminal[0].payload.get("notice_code") == "DRILL_CKPT_INCOMPAT"
    assert not any(
        e.event_type == "run.completed" for e in facade_d.list_journal("cth_f11d")
    )

def test_stop_race_unique_terminal_cancel_wins() -> None:
    """DRILL-F12／MAP-11：cancel×完成竞态窗 → 唯一终态；cancel 胜出禁助手 succeeded。"""
    facade = reset_classroom_v2_facade()
    thread = facade.create_thread(
        owner_user_id="usr_f12",
        command=CreateThreadCommand(goal_id="g1", curriculum_version="cv1"),
        thread_id="cth_f12",
    )
    accepted = facade.accept_run(
        owner_user_id="usr_f12",
        thread_id=thread.thread_id,
        command=AcceptRunCommand(
            intent="user_turn",
            input={"text": "teach"},
            context_refs=[],
        ),
        idempotency_key="idem-f12",
    )
    claim = facade.claim_run(worker_id="w_f12")
    assert claim is not None
    facade.mark_run_started(claim=claim)

    def _cancel_in_window() -> None:
        facade.request_cancel(
            owner_user_id="usr_f12",
            run_id=accepted.run_id,
            idempotency_key="idem-f12-cancel",
        )

    set_drill_fault_mode_for_tests("stop_race")
    set_stop_race_mid_hook_for_tests(_cancel_in_window)

    # 图侧已「完成」；竞态窗内 cancel 落地 → CAS 取消胜出
    event = facade.finalize_run(
        claim=claim,
        result=TeachGraphResult(
            terminal_status="succeeded",
            outcome="completed",
            original_task_completed=True,
            event_type="run.completed",
            message="should_not_commit_as_succeeded",
        ),
    )
    assert event.event_type == "run.cancelled"
    assert event.payload.get("status") == "cancelled"
    assert event.payload.get("drill_fault_scene") == "stop_race"
    assert event.payload.get("drill_id") == "DRILL-F12"
    assert "should_not_commit_as_succeeded" not in str(event.payload.get("message") or "")

    run = facade.get_run(accepted.run_id)
    assert run is not None
    assert run.status == "cancelled"
    assert run.outcome == "cancelled"

    terminal = [
        e
        for e in facade.list_journal(thread.thread_id)
        if e.event_type in ("run.completed", "run.failed", "run.cancelled")
    ]
    assert len(terminal) == 1
    assert terminal[0].event_type == "run.cancelled"

    # 二次试图写 succeeded → CONFLICT；无双终态
    with pytest.raises(AppError) as second:
        facade.finalize_run(
            claim=claim,
            result=TeachGraphResult(
                terminal_status="succeeded",
                outcome="completed",
                original_task_completed=True,
                event_type="run.completed",
            ),
        )
    assert second.value.code == "CONFLICT_REJECT"
    terminal2 = [
        e
        for e in facade.list_journal(thread.thread_id)
        if e.event_type in ("run.completed", "run.failed", "run.cancelled")
    ]
    assert len(terminal2) == 1


def test_imp15_accept_precommit_still_arms() -> None:
    """回归：第一波取值仍合法共存。"""
    s = _settings(la_drill_fault="accept_precommit")
    assert s.effective_drill_fault == "accept_precommit"


def test_imp16_worker_crash_still_arms() -> None:
    """回归：第二波取值仍合法共存。"""
    s = _settings(la_drill_fault="worker_crash")
    assert s.effective_drill_fault == "worker_crash"
