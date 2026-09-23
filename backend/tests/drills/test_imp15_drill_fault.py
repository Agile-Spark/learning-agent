"""IMP-15b · LA_DRILL_FAULT 进程内接线（云舟开关语义＋三场景挂接）。

负向：≠ YZ／Compose 真机／DRILL 全表绿；禁与 LA_DRILL_REDIS_FAULT 混勾。
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from pydantic import ValidationError

from app.agents.classroom.graph import ClassroomTeachGraph
from app.core.config import Settings, get_settings
from app.core.drill_fault import (
    get_effective_drill_fault_mode,
    is_accept_precommit_fault_active,
    is_ckpt_write_fault_active,
    is_help_reply_fault_active,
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


def test_drill_fault_defaults_off() -> None:
    s = _settings()
    assert s.la_drill_fault == "off"
    assert s.effective_drill_fault == "off"
    assert get_effective_drill_fault_mode(s) == "off"


def test_accept_precommit_arms_in_test_env() -> None:
    s = _settings(la_drill_fault="accept_precommit")
    assert s.effective_drill_fault == "accept_precommit"
    assert is_accept_precommit_fault_active(s) is True
    assert is_help_reply_fault_active(s) is False
    assert is_ckpt_write_fault_active(s) is False


def test_production_refuses_non_off() -> None:
    with pytest.raises(ValidationError, match="LA_DRILL_FAULT"):
        _settings(
            app_env="production",
            model_gateway_mode="live",
            la_drill_fault="accept_precommit",
        )
    with pytest.raises(ValidationError, match="LA_DRILL_FAULT"):
        _settings(
            app_env="prod",
            model_gateway_mode="live",
            la_drill_fault="ckpt_write",
        )


def test_staging_ignores_non_off() -> None:
    s = _settings(app_env="staging", la_drill_fault="help_reply")
    assert s.la_drill_fault == "off"
    assert get_effective_drill_fault_mode(s) == "off"


def test_invalid_mode_raises() -> None:
    with pytest.raises(ValidationError, match="LA_DRILL_FAULT"):
        _settings(la_drill_fault="redis_down")


def test_accept_precommit_no_half_write_then_retry() -> None:
    """DRILL-F7／MAP-01：commit 前失败 → 无 Run；关钩后同键可重受理。"""
    facade = reset_classroom_v2_facade()
    thread = facade.create_thread(
        owner_user_id="usr_f7",
        command=CreateThreadCommand(goal_id="g1", curriculum_version="cv1"),
        thread_id="cth_f7",
    )
    key = "idem-f7-retry"
    cmd = AcceptRunCommand(intent="user_turn", input={"text": "hi"}, context_refs=[])

    set_drill_fault_mode_for_tests("accept_precommit")
    with pytest.raises(AppError, match="accept_precommit") as exc_info:
        facade.accept_run(
            owner_user_id="usr_f7",
            thread_id=thread.thread_id,
            command=cmd,
            idempotency_key=key,
        )
    assert exc_info.value.code == "DRILL_ACCEPT_PRECOMMIT"
    assert exc_info.value.details.get("drill_fault_scene") == "accept_precommit"
    assert exc_info.value.details.get("drill_id") == "DRILL-F7"

    view = facade.get_thread(owner_user_id="usr_f7", thread_id=thread.thread_id)
    assert view is not None
    assert view.active_run_id is None
    assert view.event_head == 0
    assert facade.list_journal(thread.thread_id) == []

    set_drill_fault_mode_for_tests("off")
    accepted = facade.accept_run(
        owner_user_id="usr_f7",
        thread_id=thread.thread_id,
        command=cmd,
        idempotency_key=key,
    )
    assert accepted.replayed is False
    assert accepted.status == "queued"
    assert facade.get_run(accepted.run_id) is not None


def test_help_reply_keeps_help_accept_no_double_write() -> None:
    """DRILL-F9／MAP-05：Help 受理保留；回复失败；关钩后补回复不双写求助。"""
    facade = reset_classroom_v2_facade()
    thread = facade.create_thread(
        owner_user_id="usr_f9",
        command=CreateThreadCommand(goal_id="g1", curriculum_version="cv1"),
        thread_id="cth_f9",
    )
    key = "idem-f9-help"
    cmd = AcceptRunCommand(
        intent="request_help",
        input={"text": "need help"},
        context_refs=[],
    )
    accepted = facade.accept_run(
        owner_user_id="usr_f9",
        thread_id=thread.thread_id,
        command=cmd,
        idempotency_key=key,
    )
    assert accepted.task_semantics == "explicit_help"
    help_run_id = accepted.run_id

    set_drill_fault_mode_for_tests("help_reply")
    agent = ClassroomTeachGraph()
    with pytest.raises(AppError, match="help_reply") as exc_info:
        agent.run_turn(
            fixed_input={
                "run_id": help_run_id,
                "task_semantics": "explicit_help",
                "owner_user_id": "usr_f9",
            }
        )
    assert exc_info.value.code == "DRILL_HELP_REPLY"
    assert exc_info.value.details.get("drill_id") == "DRILL-F9"

    # Help 受理权威仍在；同键重受理＝回放，不双写
    replay = facade.accept_run(
        owner_user_id="usr_f9",
        thread_id=thread.thread_id,
        command=cmd,
        idempotency_key=key,
    )
    assert replay.replayed is True
    assert replay.run_id == help_run_id
    journal = facade.list_journal(thread.thread_id)
    assert len([e for e in journal if e.event_type == "run.accepted"]) == 1

    set_drill_fault_mode_for_tests("off")
    result = agent.run_turn(
        fixed_input={
            "run_id": help_run_id,
            "task_semantics": "explicit_help",
            "owner_user_id": "usr_f9",
        }
    )
    assert result.get("help_receipt") is not None
    assert result.get("status") in ("succeeded", "failed")


def test_ckpt_write_keeps_authority_no_second_commit() -> None:
    """DRILL-F1-c／MAP-07：finalize 后 ckpt 失败；权威保留；禁二次 Commit。"""
    facade = reset_classroom_v2_facade()
    thread = facade.create_thread(
        owner_user_id="usr_f1c",
        command=CreateThreadCommand(goal_id="g1", curriculum_version="cv1"),
        thread_id="cth_f1c",
    )
    accepted = facade.accept_run(
        owner_user_id="usr_f1c",
        thread_id=thread.thread_id,
        command=AcceptRunCommand(
            intent="user_turn",
            input={"text": "teach"},
            context_refs=[],
        ),
        idempotency_key="idem-f1c",
    )

    set_drill_fault_mode_for_tests("ckpt_write")
    claim = facade.claim_run(worker_id="w_f1c")
    assert claim is not None
    with pytest.raises(AppError) as raised:
        facade.process_claimed_run(claim=claim, renew_before_invoke=True)
    assert raised.value.code == "DRILL_CKPT_WRITE"
    assert raised.value.details.get("drill_fault_scene") == "ckpt_write"
    assert raised.value.details.get("drill_id") == "DRILL-F1-c"

    run = facade.get_run(accepted.run_id)
    assert run is not None
    assert run.status in ("succeeded", "failed")
    journal = facade.list_journal(thread.thread_id)
    terminal = [
        e
        for e in journal
        if e.event_type in ("run.completed", "run.failed", "run.cancelled")
    ]
    assert len(terminal) == 1

    from app.modules.classroom.ports.teach_graph import TeachGraphResult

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

    # drain：无 queued → 0；已终态 journal 不膨胀
    journal_before = len(facade.list_journal(thread.thread_id))
    n = drain_classroom_v2_runs(worker_id="w_f1c_drain", max_runs=1)
    assert n == 0
    assert len(facade.list_journal(thread.thread_id)) == journal_before


def test_drain_ckpt_write_does_not_second_finalize() -> None:
    """drain 遇 DRILL_CKPT_WRITE 不得 _best_effort_fail 二次写终态。"""
    facade = reset_classroom_v2_facade()
    facade.create_thread(
        owner_user_id="usr_f1c_d",
        command=CreateThreadCommand(goal_id="g1", curriculum_version="cv1"),
        thread_id="cth_f1c_d",
    )
    accepted = facade.accept_run(
        owner_user_id="usr_f1c_d",
        thread_id="cth_f1c_d",
        command=AcceptRunCommand(
            intent="user_turn",
            input={"text": "teach"},
            context_refs=[],
        ),
        idempotency_key="idem-f1c-d",
    )
    set_drill_fault_mode_for_tests("ckpt_write")
    n = drain_classroom_v2_runs(worker_id="w_f1c_d", max_runs=1)
    assert n == 1
    run = facade.get_run(accepted.run_id)
    assert run is not None
    assert run.status in ("succeeded", "failed")
    terminal = [
        e
        for e in facade.list_journal("cth_f1c_d")
        if e.event_type in ("run.completed", "run.failed", "run.cancelled")
    ]
    assert len(terminal) == 1
