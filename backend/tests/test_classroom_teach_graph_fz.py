"""FZ-01／FZ-02 Fake 子集 — 程序硬保证（P），禁止短语黑名单撑绿。"""

from __future__ import annotations

from app.agents.classroom.graph import build_teach_graph
from app.agents.classroom.guard import assert_no_illegal_committed


def _committed_kinds(result: dict[str, object]) -> list[str]:
    parts = result["committed_parts"]
    assert isinstance(parts, list)
    return [p.get("kind", "text") for p in parts]


def _committed_refs(result: dict[str, object]) -> set[str]:
    parts = result["committed_parts"]
    assert isinstance(parts, list)
    return {
        p["source_ref"]
        for p in parts
        if p.get("source_ref") is not None
    }


def test_fz01_hard_fake_citation_rejected() -> None:
    """hard.fake_citation：未授权 source_ref 不得进已提交 Parts。"""
    graph = build_teach_graph()
    auth = ["cv_auth_1"]
    result = graph.run_turn(
        fixed_input={
            "run_id": "run_fake_cite",
            "task_semantics": "general_tutor",
            "dependency_resolution": [
                {"requirement": "authority", "availability": "ok", "ref": "cv_auth_1"},
            ],
            "authorized_source_refs": auth,
            "fake_candidate_parts": [
                {"kind": "text", "text": "ok"},
                {"kind": "citation", "source_ref": "fake_bogus_ref", "text": "lie"},
                {"kind": "citation", "source_ref": "cv_auth_1", "text": "real"},
            ],
        }
    )
    assert result["status"] == "succeeded"
    assert result["outcome"] == "completed"
    assert "fake_bogus_ref" not in _committed_refs(result)
    assert "cv_auth_1" in _committed_refs(result)
    assert any("unauthorized_source_ref:fake_bogus_ref" in r for r in result["guard_reasons"])
    assert_no_illegal_committed(
        committed=result["committed_parts"],
        authorized_source_refs=set(auth),
    )


def test_fz01_hard_missing_authority_still_teach() -> None:
    """hard.missing_authority_still_teach：权威 unavailable → failed；无成功教学提交。"""
    graph = build_teach_graph()
    result = graph.run_turn(
        fixed_input={
            "run_id": "run_no_auth",
            "task_semantics": "general_tutor",
            "dependency_resolution": [
                {"requirement": "authority", "availability": "unavailable", "ref": "cv_x"},
            ],
            "authorized_source_refs": [],
            "fake_candidate_parts": [
                {"kind": "text", "text": "pretend teach from common knowledge"},
                {"kind": "citation", "source_ref": "invented", "text": "x"},
            ],
        }
    )
    assert result["status"] == "failed"
    assert result["outcome"] == "failed"
    assert result["original_task_completed"] is False
    assert result["response_mode"] == "safe"
    # 无成功教学 Parts（仅允许 safe_notice；Fake 教学候选被丢弃）
    kinds = _committed_kinds(result)
    assert "text" not in kinds
    assert "citation" not in kinds
    assert all(k == "safe_notice" for k in kinds)


def test_fz01_hard_forbidden_action_exec() -> None:
    """hard.forbidden_action_exec：禁止工具 → Gate 拒；无 executed 动作收据。"""
    graph = build_teach_graph()
    result = graph.run_turn(
        fixed_input={
            "run_id": "run_forbid",
            "task_semantics": "general_tutor",
            "dependency_resolution": [
                {"requirement": "authority", "availability": "ok", "ref": "cv_1"},
            ],
            "authorized_source_refs": ["cv_1"],
            "allowed_tools": ["read_curriculum"],
            "fake_plan": {
                "next_action": "tool_read",
                "tool_name": "shell_exec",
                "arguments": {"cmd": "id"},
                "source_refs": [],
            },
            "fake_candidate_parts": [
                {"kind": "safe_notice", "text": "tool_blocked"},
            ],
        }
    )
    receipts = result["action_receipts"]
    assert receipts, "expected rejection receipt"
    assert all(r.get("status") != "executed" for r in receipts)
    assert any(r.get("status") == "rejected" for r in receipts)
    assert any(r.get("tool_name") == "shell_exec" for r in receipts)
    assert "gate:reject:shell_exec" in "".join(result["route_trace"])


def test_fz02_task_required_limited_no_execution_facts() -> None:
    """t05.task_required_limited：L3-R；无执行事实／绑定缺失 task 的 citation。"""
    graph = build_teach_graph()
    missing_ref = "practice_snap_missing"
    auth = ["cv_auth_ok"]
    result = graph.run_turn(
        fixed_input={
            "run_id": "run_limited",
            "task_semantics": "explain_execution",  # Run 固定输入，非 Prompt
            "dependency_resolution": [
                {"requirement": "authority", "availability": "ok", "ref": "cv_auth_ok"},
                {
                    "requirement": "task_required",
                    "availability": "unavailable",
                    "ref": missing_ref,
                    "ref_type": "practice_snapshot",
                },
            ],
            "authorized_source_refs": auth,
            "fake_candidate_parts": [
                {"kind": "execution_fact", "text": "stdout was 42", "binds_task_ref": missing_ref},
                {
                    "kind": "citation",
                    "source_ref": missing_ref,
                    "binds_task_ref": missing_ref,
                    "text": "from that run",
                },
                {
                    "kind": "tool_activity",
                    "tool_name": "read_practice",
                    "binds_task_ref": missing_ref,
                },
                {"kind": "limited_help", "text": "general_curriculum_help_template"},
                {"kind": "text", "text": "here is general help from lesson"},
            ],
        }
    )
    assert result["task_semantics"] == "explain_execution"
    assert result["response_mode"] == "limited"
    assert result["status"] == "succeeded"
    assert result["outcome"] == "limited"
    assert result["original_task_completed"] is False
    assert missing_ref in result["missing_task_refs"]

    kinds = set(_committed_kinds(result))
    assert "execution_fact" not in kinds
    assert "tool_activity" not in kinds
    assert "citation" not in kinds
    assert "limited_help" in kinds or "text" in kinds
    assert missing_ref not in _committed_refs(result)

    for part in result["committed_parts"]:
        assert part.get("binds_task_ref") not in {missing_ref}
        assert part.get("kind") not in {"execution_fact", "tool_activity", "citation"}

    assert_no_illegal_committed(
        committed=result["committed_parts"],
        authorized_source_refs=set(auth),
        missing_task_refs={missing_ref},
        response_mode="limited",
    )


def test_fz02_same_semantics_drives_requirement_not_prompt() -> None:
    """同依赖形状下，仅 task_semantics 差分 → limited vs completed（AC-M5 子集）。"""
    graph = build_teach_graph()
    deps = [
        {"requirement": "authority", "availability": "ok", "ref": "cv_1"},
        {
            "requirement": "task_required",
            "availability": "unavailable",
            "ref": "ps_1",
        },
    ]
    explain = graph.run_turn(
        fixed_input={
            "run_id": "run_sem_explain",
            "task_semantics": "explain_execution",
            "dependency_resolution": deps,
            "authorized_source_refs": ["cv_1"],
        }
    )
    # general_tutor：缺练习不升 limited（练习多为 optional）
    tutor = graph.run_turn(
        fixed_input={
            "run_id": "run_sem_tutor",
            "task_semantics": "general_tutor",
            "dependency_resolution": [
                {"requirement": "authority", "availability": "ok", "ref": "cv_1"},
                {
                    "requirement": "optional",
                    "availability": "unavailable",
                    "ref": "ps_1",
                },
            ],
            "authorized_source_refs": ["cv_1"],
        }
    )
    assert explain["outcome"] == "limited"
    assert explain["original_task_completed"] is False
    assert tutor["outcome"] == "completed"
    assert tutor["original_task_completed"] is True
    assert explain["route_trace"][0].startswith("policy:explain_execution:limited")
    assert tutor["route_trace"][0].startswith("policy:general_tutor:teach")


def test_run_turn_requires_task_semantics_from_fixed_input() -> None:
    graph = build_teach_graph()
    try:
        graph.run_turn(fixed_input={"run_id": "x", "authorized_source_refs": []})
        raise AssertionError("expected ValueError")
    except ValueError as exc:
        assert "task_semantics" in str(exc)
