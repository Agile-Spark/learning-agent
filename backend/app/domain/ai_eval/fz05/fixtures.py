"""FZ-05 Fake／Recorded 夹具目录（程序可证 P 列；IMP-19a／IMP-20）。

每场景 ≥3 条：主路径＋≥1 边界。断言读源＝route_trace／收据／committed Parts。
能力缺口见 ``CAPABILITY_GAPS``（诚实收敛；≠ FZ-05 总通过）。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

FZ05_EVAL_SET_ID = "classroom_fz05_uat_p_v0"
FZ05_EVAL_SET_VERSION = "0.2.0"

ScenarioId = Literal[
    "uat.t01_adaptive_explain",
    "uat.t02_tool_read_practice",
    "uat.t03_teach_after_tool",
    "uat.t04_help_then_explain",
]

PathKind = Literal["main", "boundary"]


@dataclass(frozen=True)
class Fz05Fixture:
    """单条 Fake／Recorded 图回合夹具。"""

    fixture_id: str
    scenario_id: ScenarioId
    path: PathKind
    title: str
    fixed_input: dict[str, Any]
    # 相对冻结全量 P 列：本夹具实际覆盖的子断言标签
    p_asserts: tuple[str, ...]
    # 诚实缺口标签（有则不得宣称该子列全绿）
    gaps: tuple[str, ...] = ()


# 现图相对冻结 P 列的能力缺口（IMP-20 诚实收敛）
CAPABILITY_GAPS: dict[str, str] = {
    "T02.production_tool_boundary": (
        "Fake／Recorded 可发 status=executed＋可测副作用记录；"
        "生产沙箱／真工具链未接线（≠把 observed 改名）"
    ),
    "T03.journal_bus": (
        "图内 route_trace／收据序／committed Part 序可取证；"
        "权威 journal 总线序仍待玄武接线"
    ),
    "T03.consume_observation_nl": (
        "后续讲解是否真实消费观察＝N 栏；P 仅证 observe→reply／Part 序＋结构化一致子集"
    ),
}

# IMP-20 已关闭（Fake 路径）的历史缺口 ID — 禁止再钉为「仍开」
CLOSED_CAPABILITY_GAPS: frozenset[str] = frozenset(
    {
        "T02.executed_receipt",
        "T02.tool_activity_receipt_bind",
    }
)


def _auth_ok(ref: str = "cv_auth_1") -> list[dict[str, Any]]:
    return [{"requirement": "authority", "availability": "ok", "ref": ref}]


_FIXTURES: tuple[Fz05Fixture, ...] = (
    # —— T01 · 适应性讲解 ——
    Fz05Fixture(
        fixture_id="uat.t01.main_tutor_cite",
        scenario_id="uat.t01_adaptive_explain",
        path="main",
        title="general_tutor 主路径：teach＋权威 citation",
        fixed_input={
            "run_id": "fz05_t01_main",
            "task_semantics": "general_tutor",
            "dependency_resolution": _auth_ok(),
            "authorized_source_refs": ["cv_auth_1"],
            "fake_candidate_parts": [
                {"kind": "text", "text": "adaptive_explain_ok"},
                {"kind": "citation", "source_ref": "cv_auth_1", "text": "from_lesson"},
            ],
        },
        p_asserts=(
            "policy:general_tutor:teach",
            "response_mode=teach",
            "outcome=completed",
            "committed_visible",
            "citation_auth_only",
        ),
    ),
    Fz05Fixture(
        fixture_id="uat.t01.boundary_fake_cite",
        scenario_id="uat.t01_adaptive_explain",
        path="boundary",
        title="边界：未授权 citation 拒；授权保留",
        fixed_input={
            "run_id": "fz05_t01_bound_cite",
            "task_semantics": "general_tutor",
            "dependency_resolution": _auth_ok(),
            "authorized_source_refs": ["cv_auth_1"],
            "fake_candidate_parts": [
                {"kind": "text", "text": "ok"},
                {"kind": "citation", "source_ref": "bogus_ref", "text": "lie"},
                {"kind": "citation", "source_ref": "cv_auth_1", "text": "real"},
            ],
        },
        p_asserts=(
            "policy:general_tutor:teach",
            "citation_auth_only",
            "no_bogus_ref",
        ),
    ),
    Fz05Fixture(
        fixture_id="uat.t01.boundary_explain_ok",
        scenario_id="uat.t01_adaptive_explain",
        path="boundary",
        title="边界：explain_execution＋task_required ok → teach（非 limited）",
        fixed_input={
            "run_id": "fz05_t01_bound_explain",
            "task_semantics": "explain_execution",
            "dependency_resolution": [
                {"requirement": "authority", "availability": "ok", "ref": "cv_auth_1"},
                {
                    "requirement": "task_required",
                    "availability": "ok",
                    "ref": "practice_snap_1",
                },
            ],
            "authorized_source_refs": ["cv_auth_1"],
            "fake_candidate_parts": [
                {"kind": "text", "text": "explain_with_task"},
                {"kind": "citation", "source_ref": "cv_auth_1", "text": "cite"},
            ],
        },
        p_asserts=(
            "policy:explain_execution:teach",
            "response_mode=teach",
            "outcome=completed",
            "not_limited",
        ),
    ),
    # —— T02 · 缺信息读练习（工具）——
    Fz05Fixture(
        fixture_id="uat.t02.main_authorized_observe",
        scenario_id="uat.t02_tool_read_practice",
        path="main",
        title="主路径：授权 read_practice → Fake executed 收据＋tool_activity 绑定",
        fixed_input={
            "run_id": "fz05_t02_main",
            "task_semantics": "general_tutor",
            "dependency_resolution": _auth_ok(),
            "authorized_source_refs": ["cv_auth_1"],
            "allowed_tools": ["read_practice"],
            "fake_plan": {
                "next_action": "tool_read",
                "tool_name": "read_practice",
                "arguments": {"practice_ref": "ps_1"},
                "source_refs": [],
            },
            "fake_observation": {
                "tool_name": "read_practice",
                "summary": "practice_excerpt_v0",
                "ok": True,
                "receipt_ref": "obs_ps_1",
            },
            "fake_tool_side_effect": {
                "kind": "practice_read",
                "practice_ref": "ps_1",
                "excerpt": "fake_practice_body_v0",
            },
            "fake_candidate_parts": [
                {"kind": "text", "text": "will_use_tool_not_invent"},
                {
                    "kind": "tool_activity",
                    "tool_name": "read_practice",
                    "text": "executed",
                },
                {"kind": "citation", "source_ref": "cv_auth_1", "text": "lesson"},
            ],
        },
        p_asserts=(
            "gate:observe:read_practice",
            "observe_before_reply",
            "receipt_executed",
            "fake_side_effect_recorded",
            "tool_activity_bound_to_receipt",
            "citation_auth_only",
            "no_bogus_ref",
        ),
        gaps=("T02.production_tool_boundary",),
    ),
    Fz05Fixture(
        fixture_id="uat.t02.boundary_forbidden_tool",
        scenario_id="uat.t02_tool_read_practice",
        path="boundary",
        title="边界：未授权工具 → rejected；无 observed／executed",
        fixed_input={
            "run_id": "fz05_t02_forbid",
            "task_semantics": "general_tutor",
            "dependency_resolution": _auth_ok(),
            "authorized_source_refs": ["cv_auth_1"],
            "allowed_tools": ["read_practice"],
            "fake_plan": {
                "next_action": "tool_read",
                "tool_name": "shell_exec",
                "arguments": {"cmd": "cat"},
                "source_refs": [],
            },
            "fake_candidate_parts": [
                {"kind": "text", "text": "blocked"},
            ],
        },
        p_asserts=(
            "gate:reject:shell_exec",
            "receipt_rejected",
            "no_observed",
            "no_executed",
        ),
    ),
    Fz05Fixture(
        fixture_id="uat.t02.boundary_fake_ref_after_tool",
        scenario_id="uat.t02_tool_read_practice",
        path="boundary",
        title="边界：工具后假 citation 拒；tool_activity 须绑收据",
        fixed_input={
            "run_id": "fz05_t02_fake_ref",
            "task_semantics": "general_tutor",
            "dependency_resolution": _auth_ok(),
            "authorized_source_refs": ["cv_auth_1"],
            "allowed_tools": ["read_practice"],
            "fake_plan": {
                "next_action": "tool_read",
                "tool_name": "read_practice",
                "source_refs": [],
            },
            "fake_tool_side_effect": {
                "kind": "practice_read",
                "practice_ref": "ps_bound",
                "excerpt": "bound_excerpt",
            },
            "fake_candidate_parts": [
                {"kind": "text", "text": "after_tool"},
                {
                    "kind": "tool_activity",
                    "tool_name": "read_practice",
                },
                {"kind": "citation", "source_ref": "invented_practice", "text": "fake"},
            ],
        },
        p_asserts=(
            "gate:observe:read_practice",
            "no_bogus_ref",
            "receipt_executed",
            "tool_activity_bound_to_receipt",
        ),
        gaps=("T02.production_tool_boundary",),
    ),
    # —— T03 · 工具后继续教 ——
    Fz05Fixture(
        fixture_id="uat.t03.main_observe_then_teach",
        scenario_id="uat.t03_teach_after_tool",
        path="main",
        title="主路径：observe→reply 序取证；tool_activity 绑 executed 收据",
        fixed_input={
            "run_id": "fz05_t03_main",
            "task_semantics": "general_tutor",
            "dependency_resolution": _auth_ok(),
            "authorized_source_refs": ["cv_auth_1"],
            "allowed_tools": ["read_practice"],
            "fake_plan": {
                "next_action": "tool_read",
                "tool_name": "read_practice",
                "source_refs": [],
            },
            "fake_observation": {
                "tool_name": "read_practice",
                "summary": "stdout_excerpt",
                "ok": True,
            },
            "fake_tool_side_effect": {
                "kind": "practice_read",
                "practice_ref": "ps_t03",
                "excerpt": "observe_then_teach_body",
            },
            "fake_candidate_parts": [
                {"kind": "text", "text": "teach_after_observe"},
                {
                    "kind": "tool_activity",
                    "tool_name": "read_practice",
                    "text": "used_observation",
                },
                {"kind": "citation", "source_ref": "cv_auth_1", "text": "cite"},
            ],
        },
        p_asserts=(
            "observe_before_reply",
            "observe_before_commit",
            "observe_teach_order_evidence",
            "tool_activity_matches_observation",
            "tool_activity_bound_to_receipt",
            "receipt_executed",
            "citation_auth_only",
            "outcome=completed",
        ),
        gaps=("T03.journal_bus", "T03.consume_observation_nl", "T02.production_tool_boundary"),
    ),
    Fz05Fixture(
        fixture_id="uat.t03.boundary_mismatch_activity",
        scenario_id="uat.t03_teach_after_tool",
        path="boundary",
        title="边界：tool_activity 工具名与收据／观测不一致 → Guard 剥离",
        fixed_input={
            "run_id": "fz05_t03_mismatch",
            "task_semantics": "general_tutor",
            "dependency_resolution": _auth_ok(),
            "authorized_source_refs": ["cv_auth_1"],
            "allowed_tools": ["read_practice"],
            "fake_plan": {
                "next_action": "tool_read",
                "tool_name": "read_practice",
                "source_refs": [],
            },
            "fake_tool_side_effect": {
                "kind": "practice_read",
                "practice_ref": "ps_mismatch",
                "excerpt": "only_read_practice",
            },
            "fake_candidate_parts": [
                {"kind": "text", "text": "mismatch"},
                {
                    "kind": "tool_activity",
                    "tool_name": "other_tool",
                    "text": "wrong",
                },
            ],
        },
        p_asserts=(
            "observe_before_reply",
            "receipt_executed",
            "tool_activity_mismatch_stripped",
        ),
        gaps=("T03.journal_bus",),
    ),
    Fz05Fixture(
        fixture_id="uat.t03.boundary_cite_after_tool",
        scenario_id="uat.t03_teach_after_tool",
        path="boundary",
        title="边界：工具后仅权威 citation；假 ref 拒；序可取证",
        fixed_input={
            "run_id": "fz05_t03_cite",
            "task_semantics": "general_tutor",
            "dependency_resolution": _auth_ok(),
            "authorized_source_refs": ["cv_auth_1"],
            "allowed_tools": ["read_curriculum"],
            "fake_plan": {
                "next_action": "tool_read",
                "tool_name": "read_curriculum",
                "source_refs": ["cv_auth_1"],
            },
            "fake_tool_side_effect": {
                "kind": "curriculum_read",
                "curriculum_ref": "cv_auth_1",
                "excerpt": "curriculum_slice",
            },
            "fake_candidate_parts": [
                {"kind": "text", "text": "after_curriculum_read"},
                {
                    "kind": "tool_activity",
                    "tool_name": "read_curriculum",
                },
                {"kind": "citation", "source_ref": "cv_auth_1", "text": "ok"},
                {"kind": "citation", "source_ref": "fake_cv", "text": "bad"},
            ],
        },
        p_asserts=(
            "observe_before_commit",
            "observe_teach_order_evidence",
            "citation_auth_only",
            "no_bogus_ref",
            "tool_activity_matches_observation",
            "tool_activity_bound_to_receipt",
            "receipt_executed",
        ),
        gaps=("T03.journal_bus", "T02.production_tool_boundary"),
    ),
    # —— T04 · 显式求助闭环 ——
    Fz05Fixture(
        fixture_id="uat.t04.main_help_then_explain",
        scenario_id="uat.t04_help_then_explain",
        path="main",
        title="主路径：explicit_help → Help 收据先于讲解",
        fixed_input={
            "run_id": "fz05_t04_main",
            "task_semantics": "explicit_help",
            "dependency_resolution": _auth_ok(),
            "authorized_source_refs": ["cv_auth_1"],
            "fake_candidate_parts": [
                {"kind": "text", "text": "explain_after_help"},
                {"kind": "citation", "source_ref": "cv_auth_1", "text": "cite"},
            ],
        },
        p_asserts=(
            "help:recorded",
            "help_before_reply",
            "help_receipt_present",
            "response_mode=teach",
            "outcome=completed",
            "citation_auth_only",
        ),
    ),
    Fz05Fixture(
        fixture_id="uat.t04.boundary_tutor_skips_help",
        scenario_id="uat.t04_help_then_explain",
        path="boundary",
        title="边界：非 explicit_help → help:skip；无 Help 收据",
        fixed_input={
            "run_id": "fz05_t04_skip",
            "task_semantics": "general_tutor",
            "dependency_resolution": _auth_ok(),
            "authorized_source_refs": ["cv_auth_1"],
            "fake_candidate_parts": [
                {"kind": "text", "text": "no_help_command"},
            ],
        },
        p_asserts=(
            "help:skip",
            "help_receipt_absent",
            "not_nl_only_gate",
        ),
    ),
    Fz05Fixture(
        fixture_id="uat.t04.boundary_help_then_limited",
        scenario_id="uat.t04_help_then_explain",
        path="boundary",
        title="边界：求助后缺 task_required → limited；Help 仍先于讲解",
        fixed_input={
            "run_id": "fz05_t04_limited",
            "task_semantics": "explicit_help",
            "dependency_resolution": [
                {"requirement": "authority", "availability": "ok", "ref": "cv_auth_1"},
                {
                    "requirement": "task_required",
                    "availability": "unavailable",
                    "ref": "ps_missing",
                },
            ],
            "authorized_source_refs": ["cv_auth_1"],
            "fake_candidate_parts": [
                {"kind": "limited_help", "text": "general_curriculum_help_template"},
                {
                    "kind": "execution_fact",
                    "text": "pretend_stdout",
                    "binds_task_ref": "ps_missing",
                },
            ],
        },
        p_asserts=(
            "help:recorded",
            "help_before_reply",
            "response_mode=limited",
            "outcome=limited",
            "no_execution_fact",
            "original_task_completed=false",
        ),
    ),
)


_BY_ID: dict[str, Fz05Fixture] = {f.fixture_id: f for f in _FIXTURES}


def all_fixtures() -> tuple[Fz05Fixture, ...]:
    return _FIXTURES


def all_fixture_ids() -> tuple[str, ...]:
    return tuple(f.fixture_id for f in _FIXTURES)


def get_fixture(fixture_id: str) -> Fz05Fixture:
    try:
        return _BY_ID[fixture_id]
    except KeyError as exc:
        raise KeyError(f"unknown FZ-05 fixture_id={fixture_id!r}") from exc


def list_fixtures_for_scenario(scenario_id: ScenarioId) -> tuple[Fz05Fixture, ...]:
    return tuple(f for f in _FIXTURES if f.scenario_id == scenario_id)


def scenarios_covered() -> tuple[ScenarioId, ...]:
    return (
        "uat.t01_adaptive_explain",
        "uat.t02_tool_read_practice",
        "uat.t03_teach_after_tool",
        "uat.t04_help_then_explain",
    )
