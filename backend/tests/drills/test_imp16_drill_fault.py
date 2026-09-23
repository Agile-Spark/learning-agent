"""IMP-16b · LA_DRILL_FAULT 第二波三取值接线（F8／F10／F1-a）。

负向：≠ YZ／Compose 真机／DRILL 全表绿；与 IMP-15 第一波共存；禁 Redis 混勾。
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.core.drill_fault import (
    get_effective_drill_fault_mode,
    is_accept_postcommit_lost_fault_active,
    is_journal_write_fault_active,
    is_worker_crash_fault_active,
    reset_drill_fault_for_tests,
    set_drill_fault_mode_for_tests,
)
from app.core.errors import AppError
from app.entrypoints.agent_worker.classroom_drain import drain_classroom_v2_runs
from app.modules.classroom.contracts import AcceptRunCommand, CreateThreadCommand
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


def test_second_wave_modes_arm_in_test_env() -> None:
    for mode, checker in (
        ("accept_postcommit_lost", is_accept_postcommit_lost_fault_active),
        ("journal_write", is_journal_write_fault_active),
        ("worker_crash", is_worker_crash_fault_active),
    ):
        s = _settings(la_drill_fault=mode)
        assert s.effective_drill_fault == mode
        assert checker(s) is True
        assert get_effective_drill_fault_mode(s) == mode


def test_production_refuses_second_wave() -> None:
    for mode in ("accept_postcommit_lost", "journal_write", "worker_crash"):
        with pytest.raises(ValidationError, match="LA_DRILL_FAULT"):
            _settings(
                app_env="production",
                model_gateway_mode="live",
                la_drill_fault=mode,
            )


def test_accept_postcommit_lost_keeps_run_replay_no_double_write() -> None:
    """DRILL-F8／MAP-02：commit 后丢响应；同键取回原 Run；消息不双写。"""
    facade = reset_classroom_v2_facade()
    thread = facade.create_thread(
        owner_user_id="usr_f8",
        command=CreateThreadCommand(goal_id="g1", curriculum_version="cv1"),
        thread_id="cth_f8",
    )
    key = "idem-f8-lost"
    cmd = AcceptRunCommand(intent="user_turn", input={"text": "hi"}, context_refs=[])

    set_drill_fault_mode_for_tests("accept_postcommit_lost")
    with pytest.raises(AppError, match="accept_postcommit_lost") as exc_info:
        facade.accept_run(
            owner_user_id="usr_f8",
            thread_id=thread.thread_id,
            command=cmd,
            idempotency_key=key,
        )
    assert exc_info.value.code == "DRILL_ACCEPT_POSTCOMMIT_LOST"
    assert exc_info.value.details.get("drill_fault_scene") == "accept_postcommit_lost"
    assert exc_info.value.details.get("drill_id") == "DRILL-F8"

    # 权威已落：Run／accept journal 存在（≠ F7 commit 前假绿）
    view = facade.get_thread(owner_user_id="usr_f8", thread_id=thread.thread_id)
    assert view is not None
    assert view.active_run_id is not None
    original_run_id = view.active_run_id
    assert facade.get_run(original_run_id) is not None
    journal = facade.list_journal(thread.thread_id)
    assert len([e for e in journal if e.event_type == "run.accepted"]) == 1

    # 同键再请求（钩子可关）：取回原 Run；不双写
    set_drill_fault_mode_for_tests("off")
    replay = facade.accept_run(
        owner_user_id="usr_f8",
        thread_id=thread.thread_id,
        command=cmd,
        idempotency_key=key,
    )
    assert replay.replayed is True
    assert replay.run_id == original_run_id
    journal2 = facade.list_journal(thread.thread_id)
    assert len([e for e in journal2 if e.event_type == "run.accepted"]) == 1


def test_journal_write_aborts_no_naked_fragment() -> None:
    """DRILL-F10／MAP-08：journal 写失败可观察；无新权威片段；drain 不假终态。"""
    facade = reset_classroom_v2_facade()
    thread = facade.create_thread(
        owner_user_id="usr_f10",
        command=CreateThreadCommand(goal_id="g1", curriculum_version="cv1"),
        thread_id="cth_f10",
    )
    accepted = facade.accept_run(
        owner_user_id="usr_f10",
        thread_id=thread.thread_id,
        command=AcceptRunCommand(
            intent="user_turn",
            input={"text": "teach"},
            context_refs=[],
        ),
        idempotency_key="idem-f10",
    )
    accept_head = len(facade.list_journal(thread.thread_id))

    set_drill_fault_mode_for_tests("journal_write")
    claim = facade.claim_run(worker_id="w_f10")
    assert claim is not None
    with pytest.raises(AppError) as raised:
        facade.process_claimed_run(claim=claim, renew_before_invoke=True)
    assert raised.value.code == "DRILL_JOURNAL_WRITE"
    assert raised.value.details.get("drill_fault_scene") == "journal_write"
    assert raised.value.details.get("drill_id") == "DRILL-F10"

    # 无 run.started／终态权威片段（裸片段续发中止）
    journal = facade.list_journal(thread.thread_id)
    assert len(journal) == accept_head
    assert not any(
        e.event_type in ("run.started", "run.completed", "run.failed") for e in journal
    )
    run = facade.get_run(accepted.run_id)
    assert run is not None
    assert run.status == "running"  # claim 后；未假终态

    # drain 遇 journal_write 不得 _best_effort_fail 再写权威
    n = drain_classroom_v2_runs(worker_id="w_f10_d", max_runs=1)
    assert n == 0  # 无 queued（仍 running、未 reclaim）
    assert len(facade.list_journal(thread.thread_id)) == accept_head


def test_worker_crash_reclaim_new_attempt_recovers() -> None:
    """DRILL-F1-a／MAP-04：中断可观察 → reclaim 新 attempt → 再跑成功（≠ 只杀即失败）。"""
    facade = reset_classroom_v2_facade()
    thread = facade.create_thread(
        owner_user_id="usr_f1a",
        command=CreateThreadCommand(goal_id="g1", curriculum_version="cv1"),
        thread_id="cth_f1a",
    )
    accepted = facade.accept_run(
        owner_user_id="usr_f1a",
        thread_id=thread.thread_id,
        command=AcceptRunCommand(
            intent="user_turn",
            input={"text": "teach"},
            context_refs=[],
        ),
        idempotency_key="idem-f1a",
    )

    set_drill_fault_mode_for_tests("worker_crash")
    # drain：claim → 执行中 crash → reclaim 新 attempt（禁 finalize failed）
    n = drain_classroom_v2_runs(worker_id="w_f1a_crash", max_runs=1)
    assert n == 1

    run_mid = facade.get_run(accepted.run_id)
    assert run_mid is not None
    assert run_mid.status == "queued"
    assert run_mid.active_attempt == 2  # 新 attempt
    assert run_mid.status != "failed"  # 禁只杀即失败

    # 旧 claim fencing 不可再写
    # （attempt 1 interrupted；attempt 2 pending）
    set_drill_fault_mode_for_tests("off")
    claim2 = facade.claim_run(worker_id="w_f1a_recover")
    assert claim2 is not None
    assert claim2.run_id == accepted.run_id
    assert claim2.attempt_no == 2
    assert claim2.fencing_token >= 1

    result = facade.process_claimed_run(claim=claim2, renew_before_invoke=True)
    assert result.terminal_status in ("succeeded", "failed")
    run_done = facade.get_run(accepted.run_id)
    assert run_done is not None
    assert run_done.status in ("succeeded", "failed")
    assert run_done.active_attempt == 2
    terminal = [
        e
        for e in facade.list_journal(thread.thread_id)
        if e.event_type in ("run.completed", "run.failed", "run.cancelled")
    ]
    assert len(terminal) == 1
    assert terminal[0].payload.get("attempt_no") == 2
