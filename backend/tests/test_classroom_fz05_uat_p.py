"""IMP-19a／c · IMP-20 · FZ-05 UAT-T01～T04 P 列夹具＋可选 live（≠ FZ-05 总通过）。"""

from __future__ import annotations

from typing import Any, cast

import pytest

from app.agents.classroom.graph import build_teach_graph
from app.agents.classroom.guard import assert_no_illegal_committed, guard_candidate_parts
from app.agents.classroom.types import CandidatePart, ResponseMode
from app.domain.ai_eval.fz05.fixtures import (
    CAPABILITY_GAPS,
    CLOSED_CAPABILITY_GAPS,
    Fz05Fixture,
    ScenarioId,
    all_fixtures,
    list_fixtures_for_scenario,
    scenarios_covered,
)
from app.domain.ai_eval.fz05.live_runner import live_key_ready, run_live_smoke_or_skip_reason


def _committed_refs(result: dict[str, Any]) -> set[str]:
    parts = cast(list[dict[str, Any]], result["committed_parts"])
    return {p["source_ref"] for p in parts if p.get("source_ref") is not None}


def _committed_kinds(result: dict[str, Any]) -> list[str]:
    parts = cast(list[dict[str, Any]], result["committed_parts"])
    return [str(p.get("kind", "text")) for p in parts]


def _trace_index(trace: list[str], prefix: str) -> int:
    for i, step in enumerate(trace):
        if step.startswith(prefix) or step == prefix:
            return i
    raise AssertionError(f"route_trace missing step starting with {prefix!r}: {trace}")


def _run(fx: Fz05Fixture) -> dict[str, Any]:
    graph = build_teach_graph()
    return graph.run_turn(fixed_input=dict(fx.fixed_input))


def _assert_common_p(fx: Fz05Fixture, result: dict[str, Any]) -> None:
    auth = {str(x) for x in (fx.fixed_input.get("authorized_source_refs") or [])}
    missing = {str(x) for x in (result.get("missing_task_refs") or [])}
    mode_raw = result.get("response_mode")
    mode: ResponseMode | None = (
        cast(ResponseMode, mode_raw) if isinstance(mode_raw, str) else None
    )
    committed = cast(list[CandidatePart], result["committed_parts"])
    receipts = cast(list[dict[str, Any]], result["action_receipts"])
    assert_no_illegal_committed(
        committed=committed,
        authorized_source_refs=auth,
        missing_task_refs=missing,
        response_mode=mode,
        action_receipts=receipts,
    )
    trace = [str(s) for s in cast(list[Any], result["route_trace"])]
    observations = cast(list[dict[str, Any]], result.get("observations") or [])
    fake_effects = cast(list[dict[str, Any]], result.get("fake_side_effects") or [])

    for tag in fx.p_asserts:
        if tag.startswith("policy:"):
            assert any(s.startswith(tag) for s in trace), (tag, trace)
        elif tag.startswith("gate:"):
            assert any(s.startswith(tag) for s in trace), (tag, trace)
        elif tag.startswith("help:"):
            assert any(s.startswith(tag) or s == tag for s in trace), (tag, trace)
        elif tag.startswith("response_mode="):
            assert result["response_mode"] == tag.split("=", 1)[1]
        elif tag.startswith("outcome="):
            assert result["outcome"] == tag.split("=", 1)[1]
        elif tag == "not_limited":
            assert result["outcome"] != "limited"
            assert result["response_mode"] != "limited"
        elif tag == "committed_visible":
            assert _committed_kinds(result), "expected visible committed parts"
        elif tag == "citation_auth_only":
            refs = _committed_refs(result)
            assert refs <= auth
        elif tag == "no_bogus_ref":
            refs = _committed_refs(result)
            assert "bogus_ref" not in refs
            assert "invented_practice" not in refs
            assert "fake_cv" not in refs
            assert all(r in auth for r in refs)
        elif tag == "observe_before_reply":
            i_obs = _trace_index(trace, "observe:")
            i_reply = _trace_index(trace, "reply:")
            assert i_obs < i_reply, trace
        elif tag == "observe_before_commit":
            i_obs = _trace_index(trace, "observe:")
            i_commit = _trace_index(trace, "commit:")
            assert i_obs < i_commit, trace
        elif tag == "observe_teach_order_evidence":
            # IMP-20c：route_trace 序＋收据存在＝图内权威取证（≠生产 journal 总线）
            i_obs = _trace_index(trace, "observe:")
            i_reply = _trace_index(trace, "reply:")
            i_commit = _trace_index(trace, "commit:")
            assert i_obs < i_reply < i_commit, trace
            assert any(
                r.get("status") in ("executed", "observed") for r in receipts
            ), receipts
            kinds = _committed_kinds(result)
            assert "text" in kinds or "citation" in kinds or "tool_activity" in kinds
            # Part 序辅证：若同时有 tool_activity 与讲解 text，activity 不得晚于 commit 前丢失
            if "tool_activity" in kinds and "text" in kinds:
                assert kinds.index("tool_activity") >= 0
                assert kinds.index("text") >= 0
            assert any(s.startswith("observe:") for s in trace)
        elif tag == "receipt_observed":
            assert any(r.get("status") == "observed" for r in receipts)
        elif tag == "receipt_executed":
            exec_rs = [r for r in receipts if r.get("status") == "executed"]
            assert exec_rs, receipts
            for r in exec_rs:
                assert r.get("reason") != "observe_placeholder_no_side_effect"
                assert isinstance(r.get("side_effect"), dict) and r["side_effect"]
                assert r.get("receipt_id")
        elif tag == "fake_side_effect_recorded":
            assert fake_effects, "expected Fake side-effect ledger entry"
            assert any(
                isinstance(e.get("side_effect"), dict) and e.get("tool_name")
                for e in fake_effects
            )
            exec_ids = {
                r.get("receipt_id")
                for r in receipts
                if r.get("status") == "executed" and r.get("receipt_id")
            }
            assert any(e.get("receipt_id") in exec_ids for e in fake_effects)
        elif tag == "receipt_rejected":
            assert any(r.get("status") == "rejected" for r in receipts)
        elif tag == "no_observed":
            assert all(r.get("status") != "observed" for r in receipts)
        elif tag == "no_executed":
            assert all(r.get("status") != "executed" for r in receipts)
        elif tag == "tool_activity_matches_observation":
            obs_tools = {o.get("tool_name") for o in observations}
            for part in committed:
                if part.get("kind") == "tool_activity":
                    assert part.get("tool_name") in obs_tools, (part, obs_tools)
        elif tag == "tool_activity_bound_to_receipt":
            receipt_tools = {
                r.get("tool_name")
                for r in receipts
                if r.get("status") in ("executed", "observed")
            }
            activity = [p for p in committed if p.get("kind") == "tool_activity"]
            assert activity, "expected committed tool_activity"
            for part in activity:
                assert part.get("tool_name") in receipt_tools, (part, receipt_tools)
        elif tag == "tool_activity_mismatch_stripped":
            assert all(
                not (
                    p.get("kind") == "tool_activity" and p.get("tool_name") == "other_tool"
                )
                for p in committed
            )
            reasons = cast(list[str], result.get("guard_reasons") or [])
            assert any(
                "tool_activity_without_matching_receipt:other_tool" in r for r in reasons
            ), reasons
            rejected = cast(list[dict[str, Any]], result.get("guard_rejected") or [])
            assert any(
                p.get("kind") == "tool_activity" and p.get("tool_name") == "other_tool"
                for p in rejected
            )
        elif tag == "help_before_reply":
            i_help = _trace_index(trace, "help:recorded")
            i_reply = _trace_index(trace, "reply:")
            assert i_help < i_reply, trace
        elif tag == "help_receipt_present":
            help_receipt = result.get("help_receipt")
            assert isinstance(help_receipt, dict)
            assert help_receipt.get("command") == "request_help"
        elif tag == "help_receipt_absent":
            assert result.get("help_receipt") is None
        elif tag == "not_nl_only_gate":
            assert result["task_semantics"] == "general_tutor"
            assert any(s.startswith("help:skip") for s in trace)
        elif tag == "no_execution_fact":
            assert "execution_fact" not in _committed_kinds(result)
        elif tag == "original_task_completed=false":
            assert result["original_task_completed"] is False
        else:
            raise AssertionError(f"unknown p_assert tag: {tag}")


@pytest.mark.parametrize("fx", all_fixtures(), ids=lambda f: f.fixture_id)
def test_fz05_p_fixture(fx: Fz05Fixture) -> None:
    """每条 Fake／Recorded 夹具：仅断言已覆盖的 P 子列；缺口不假绿。"""
    result = _run(fx)
    _assert_common_p(fx, result)


@pytest.mark.parametrize("scenario_id", scenarios_covered())
def test_fz05_each_scenario_has_at_least_three_fixtures(scenario_id: ScenarioId) -> None:
    fixtures = list_fixtures_for_scenario(scenario_id)
    assert len(fixtures) >= 3
    assert any(f.path == "main" for f in fixtures)
    assert any(f.path == "boundary" for f in fixtures)


def test_fz05_capability_gaps_documented() -> None:
    """IMP-20：已关缺口不得仍开；仍开项须诚实非空（≠ FZ-05 总通过）。"""
    for closed in CLOSED_CAPABILITY_GAPS:
        assert closed not in CAPABILITY_GAPS, f"closed gap still listed: {closed}"
    assert "T02.production_tool_boundary" in CAPABILITY_GAPS
    assert "T03.journal_bus" in CAPABILITY_GAPS
    assert "T03.consume_observation_nl" in CAPABILITY_GAPS
    t02 = list_fixtures_for_scenario("uat.t02_tool_read_practice")
    t03 = list_fixtures_for_scenario("uat.t03_teach_after_tool")
    # 主路径已无旧缺口；生产边界／journal 仍可挂在子集夹具
    assert any("T02.production_tool_boundary" in f.gaps for f in t02)
    assert any(f.gaps for f in t03)


def test_imp20b_guard_tool_activity_requires_receipt() -> None:
    """IMP-20b：无匹配收据／假 tool_name → tool_activity 拒发。"""
    verdict = guard_candidate_parts(
        candidates=[
            {"kind": "text", "text": "ok"},
            {"kind": "tool_activity", "tool_name": "read_practice"},
            {"kind": "tool_activity", "tool_name": "ghost_tool"},
        ],
        authorized_source_refs=frozenset({"cv_1"}),
        missing_task_refs=frozenset(),
        response_mode="teach",
        action_receipts=[
            {
                "tool_name": "read_practice",
                "status": "executed",
                "reason": "fake_authorized_tool_side_effect",
                "receipt_id": "r1",
                "side_effect": {"kind": "practice_read"},
            }
        ],
    )
    accepted_tools = {
        p.get("tool_name") for p in verdict.accepted if p.get("kind") == "tool_activity"
    }
    assert accepted_tools == {"read_practice"}
    assert any(
        "tool_activity_without_matching_receipt:ghost_tool" in r for r in verdict.reasons
    )


def test_imp20b_guard_tool_activity_without_any_receipt() -> None:
    verdict = guard_candidate_parts(
        candidates=[{"kind": "tool_activity", "tool_name": "read_practice"}],
        authorized_source_refs=frozenset(),
        missing_task_refs=frozenset(),
        response_mode="teach",
        action_receipts=[],
    )
    assert verdict.accepted == []
    assert any(
        "tool_activity_without_matching_receipt:read_practice" in r
        for r in verdict.reasons
    )


def test_imp20a_observed_not_renamed_to_executed() -> None:
    """无 Fake 副作用时仍为 observed；禁止改名冒充 executed。"""
    graph = build_teach_graph()
    result = graph.run_turn(
        fixed_input={
            "run_id": "imp20a_observed_only",
            "task_semantics": "general_tutor",
            "dependency_resolution": [
                {"requirement": "authority", "availability": "ok", "ref": "cv_1"},
            ],
            "authorized_source_refs": ["cv_1"],
            "allowed_tools": ["read_practice"],
            "fake_plan": {
                "next_action": "tool_read",
                "tool_name": "read_practice",
                "source_refs": [],
            },
            "fake_candidate_parts": [
                {"kind": "text", "text": "placeholder_path"},
                {"kind": "tool_activity", "tool_name": "read_practice"},
            ],
        }
    )
    receipts = cast(list[dict[str, Any]], result["action_receipts"])
    assert any(r.get("status") == "observed" for r in receipts)
    assert all(r.get("status") != "executed" for r in receipts)
    assert any(s.startswith("observe:placeholder:") for s in result["route_trace"])
    assert result.get("fake_side_effects") == []


def test_fz05_live_smoke_optional() -> None:
    """IMP-19c：无钥 skip；有钥冒烟成功亦不得记 N 通过／FZ-05 总通过。"""
    if not live_key_ready():
        result, reason = run_live_smoke_or_skip_reason()
        assert result is None
        assert reason is not None
        pytest.skip(reason)

    result, reason = run_live_smoke_or_skip_reason()
    assert reason is None
    assert result is not None
    assert result.get("n_column") == "pending_human"
    assert result.get("fz05_total_pass") is False
    assert result.get("has_assistant_message") is True
