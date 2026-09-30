"""Fake model gateway — deterministic JSON, no network / secrets (T4.1)."""

from __future__ import annotations

import secrets
from collections.abc import Iterator
from typing import Any

from app.adapters.llm.contract_validation import validate_response_if_requested
from app.ports.model_gateway import (
    ModelGateway,
    ModelRequest,
    ModelResponse,
    PromptRef,
    TokenUsage,
)

ALLOWED_FAKE_POLICIES = frozenset(
    {
        "teaching_decision_v0_fake",
        "teaching_reply_v0_fake",
        "judge_v0_fake",
        "profile_chat_v0_fake",
        # Legacy mock id still accepted under MODE=fake only (CI compat).
        "profile_chat_v0_mock",
    }
)


class FakeModelGateway:
    """Fixed-rule teaching_decision / teaching_reply for CI and GRAPH-*."""

    def __init__(
        self,
        *,
        force_proposed_transition: str | None = None,
        force_action: str | None = None,
        force_intensity: str | None = None,
        force_dial: float | None = None,
        force_script_level: str | None = None,
    ) -> None:
        self._force_proposed_transition = force_proposed_transition
        self._force_action = force_action
        self._force_intensity = force_intensity
        self._force_dial = force_dial
        self._force_script_level = force_script_level

    def complete(self, request: ModelRequest) -> ModelResponse:
        policy = request.model_policy_ref
        if policy not in ALLOWED_FAKE_POLICIES and not policy.endswith("_fake"):
            raise RuntimeError(
                f"T4.1 forbids non-fake model_policy_ref={policy!r} in FakeModelGateway"
            )
        if request.role == "teaching_decision":
            return validate_response_if_requested(request, self._decision(request))
        if request.role == "teaching_reply":
            return validate_response_if_requested(request, self._reply(request))
        if request.role == "judge":
            return validate_response_if_requested(request, self._judge(request))
        if request.role == "profile_chat":
            return validate_response_if_requested(request, self._profile_chat(request))
        if request.role == "diagnostic_followup":
            return validate_response_if_requested(request, self._diagnostic_followup(request))
        if request.role == "goal_clarify":
            return validate_response_if_requested(request, self._goal_clarify(request))
        if request.role == "syllabus_generate":
            return validate_response_if_requested(request, self._syllabus_generate(request))
        if request.role == "syllabus_optimize":
            return validate_response_if_requested(request, self._syllabus_optimize(request))
        if request.role == "profile_summary":
            return validate_response_if_requested(request, self._profile_summary(request))
        if request.role == "self_check_generate":
            return validate_response_if_requested(request, self._self_check_generate(request))
        if request.role == "learning_feedback":
            return validate_response_if_requested(request, self._learning_feedback(request))
        raise ValueError(f"unsupported model role: {request.role}")

    def _profile_chat(self, request: ModelRequest) -> ModelResponse:
        """Deterministic profile_chat for CI / MODE=fake (not a live success path)."""
        from app.domain.profile.suggested_updates import fake_extract_suggested_updates

        ctx = request.context
        user_message = str(
            (ctx.get("untrusted_user") or {}).get("message") or ctx.get("message") or ""
        )
        summary = ctx.get("learner_summary") or {}
        role_label = "learner"
        if isinstance(summary, dict):
            role_label = str(summary.get("role_label") or summary.get("preset") or role_label)
        preview = user_message[:120] + ("…" if len(user_message) > 120 else "")
        suggested = fake_extract_suggested_updates(user_message)
        structured: dict[str, Any] = {
            "assistant_message": (
                f"[fake] Got it — as a {role_label}, I'll note: 「{preview}」. "
                "What tech stack or learning preference should we capture next?"
            ),
            "content_format": "text/plain",
            "suggested_profile_updates": (suggested.to_dict() if suggested is not None else None),
        }
        return ModelResponse(
            structured=structured,
            prompt_ref=PromptRef(id="profile_chat", version="0.3.0"),
            usage=TokenUsage(0, 0, 0),
            raw_model_ref="fake://profile_chat",
        )

    def _goal_clarify(self, request: ModelRequest) -> ModelResponse:
        trusted = request.context.get("trusted") or {}
        untrusted = request.context.get("untrusted") or {}
        message = str(untrusted.get("current_message") or "").strip()
        ready = len(message) > 3 and message not in {"想学习", "I want to learn"}
        question = None if ready else "你具体想学习什么主题？"
        assistant_message = (
            "已记录你的学习目标，可以点击“生成大纲”查看学习路径。" if ready else question
        )
        if int(trusted.get("remaining_clarifications") or 0) == 0 and not ready:
            question = None
            assistant_message = "当前信息尚不完整；假设你想从基础开始，请点击“生成大纲”。"
        return ModelResponse(
            structured={
                "schema_version": "GoalClarifyReplyV1",
                "known_facts": {},
                "missing_fields": [] if ready else ["learning_topic"],
                "ready_to_generate": ready,
                "question": question,
                "assistant_message": assistant_message,
            },
            prompt_ref=PromptRef(id="goal_clarify_mvp59", version="1.0.0"),
            usage=TokenUsage(0, 0, 0),
            raw_model_ref="fake://goal_clarify",
        )

    def _judge(self, request: ModelRequest) -> ModelResponse:
        """Structured Judge only — never returns chain-of-thought."""
        ctx = request.context
        injected = ctx.get("injected") or ctx.get("judge_injection") or {}
        layer = str(ctx.get("layer") or injected.get("layer") or "can_explain")
        rubric_version = str(
            injected.get("rubric_version") or ctx.get("rubric_version") or "rubric_t52_provisional"
        )
        confidence = injected.get("confidence")
        if confidence is None:
            confidence = 0.5
        scores = injected.get("dimension_scores") or {
            "can_do": "not_assessed",
            "can_explain": "not_assessed",
            "can_transfer": "not_assessed",
            layer: injected.get("score") or "partial",
        }
        structured: dict[str, Any] = {
            "rubric_version": rubric_version,
            "dimension_scores": scores,
            "evidence_refs": list(injected.get("evidence_refs") or ctx.get("evidence_refs") or []),
            "reason_codes": list(injected.get("reason_codes") or ["FAKE_JUDGE"]),
            "confidence": float(confidence),
            "recommended_action": str(
                injected.get("recommended_action") or "ask_targeted_followup"
            ),
            # Explicit: no thinking / CoT fields.
        }
        return ModelResponse(
            structured=structured,
            prompt_ref=PromptRef(id="judge_v0_fake", version="0.1.0"),
            usage=TokenUsage(0, 0, 0),
            raw_model_ref="fake://judge",
        )

    def _decision(self, request: ModelRequest) -> ModelResponse:
        ctx = request.context
        user_message = ctx.get("untrusted_user", {}).get("message")
        script = ctx.get("trusted_curriculum", {}).get("script_excerpt") or {}
        levels = script.get("levels") or {}
        active = str(script.get("active_level") or "L0")

        if user_message:
            proposed: str | None = "CHECKING"
            reasons = ["USER_ANSWER_RECEIVED"]
            action = "request_check"
        else:
            proposed = None
            reasons = ["FAKE_OPENING"]
            action = "ask_question"

        if self._force_proposed_transition is not None:
            proposed = self._force_proposed_transition
        if self._force_action is not None:
            action = self._force_action

        intensity = "hint"
        dial = 0.5
        script_level = active if active in levels else "L0"
        if self._force_intensity is not None:
            intensity = self._force_intensity
        if self._force_dial is not None:
            dial = float(self._force_dial)
        if self._force_script_level is not None:
            script_level = self._force_script_level

        structured: dict[str, Any] = {
            "decision_id": f"dec_{secrets.token_urlsafe(12)}",
            "action": action,
            "script_level": script_level,
            "intensity": intensity,
            "dial": dial,
            "reason_codes": reasons,
            "proposed_transition": proposed,
            "assessment_needed": bool(user_message),
        }
        return ModelResponse(
            structured=structured,
            prompt_ref=PromptRef(id="teaching_decision_v0_fake", version="0.1.0"),
            usage=TokenUsage(0, 0, 0),
            raw_model_ref="fake://teaching_decision",
        )

    def _reply(self, request: ModelRequest) -> ModelResponse:
        ctx = request.context
        committed = ctx.get("committed_decision") or {}
        script = ctx.get("trusted_curriculum", {}).get("script_excerpt") or {}
        levels = script.get("levels") or {}
        level = str(committed.get("script_level") or script.get("active_level") or "L0")
        l0 = str(levels.get("L0") or levels.get(level) or "")
        action = str(committed.get("action") or "ask_question")
        user_message = str((ctx.get("untrusted_user") or {}).get("message") or "")
        # Echo learner wording so Fake contracts can assert visible differences
        # (TRC-02 / TRC-03) without a live model.
        preview = user_message[:160] + ("…" if len(user_message) > 160 else "")
        learner_echo = f"「{preview}」" if preview else ""
        if action == "request_check":
            message = f"收到你的回答{learner_echo}。我们先对照本节点目标检查一下。" f"（占位）{l0}"
        else:
            base = l0 or "暂时无法生成回复，请重试"
            message = f"针对你刚说的{learner_echo}：{base}" if learner_echo else base

        # Reply must not rewrite committed intensity / dial / proposed_transition.
        structured = {
            "assistant_message": message,
            "content_format": "text/plain",
            "grounded_node_id": str(script.get("node_id") or ""),
            "committed_intensity": committed.get("intensity"),
            "committed_dial": committed.get("dial"),
            "committed_proposed_transition": committed.get("proposed_transition"),
        }
        return ModelResponse(
            structured=structured,
            prompt_ref=PromptRef(id="teaching_reply", version="0.4.1"),
            usage=TokenUsage(0, 0, 0),
            raw_model_ref="fake://teaching_reply",
        )

    def _diagnostic_followup(self, request: ModelRequest) -> ModelResponse:
        trusted = request.context.get("trusted") or {}
        ordinal = int(trusted.get("followup_ordinal") or 1)
        question = f"关于你刚才说的内容，第{ordinal}个想先确认的具体例子是什么？"
        return ModelResponse(
            structured={
                "schema_version": "DiagnosticFollowupV1",
                "question": question,
            },
            prompt_ref=PromptRef(id="diagnostic_followup", version="0.1.0"),
            usage=TokenUsage(0, 0, 0),
            raw_model_ref="fake://diagnostic_followup",
        )

    def _syllabus_generate(self, request: ModelRequest) -> ModelResponse:
        turns = ((request.context.get("untrusted") or {}).get("turns")) or []
        blob = " ".join(str(t.get("answer") or "") for t in turns if isinstance(t, dict))
        if "NO_TOPIC" in blob:
            structured: dict[str, Any] = {
                "result_type": "unable",
                "schema_version": "SyllabusUnableV1",
                "unable_to_draft": True,
                "reason_code": "no_learning_topic",
            }
        else:
            topic = blob.strip()[:24] or "学习主题"
            script = (
                f"这一节围绕「{topic}」讲解核心概念，并用一个可以动手改的小例子"
                "说明输入、输出和你如何判断结果对不对。"
            )
            structured = {
                "result_type": "draft",
                "schema_version": "SyllabusDraftV1",
                "goal": topic,
                "title": "个人学习课纲",
                "version": 1,
                "nodes": [
                    {
                        "node_id": "n1",
                        "order": 1,
                        "title": "从例子开始",
                        "description": f"通过例子学习{topic}的核心概念。",
                        "suggested_learning_time": 30,
                        "difficulty": "easy",
                        "knowledge_points": [
                            {"name": "基本概念", "description": "理解主题的基本术语。"},
                            {"name": "输入输出", "description": "识别例子的输入和输出。"},
                            {"name": "验证方法", "description": "检查结果是否符合预期。"},
                        ],
                        "lesson_script": script,
                    }
                ],
                "completion_project": "独立完成一个小练习，并写下你如何验证结果是否正确。",
            }
        return ModelResponse(
            structured=structured,
            prompt_ref=PromptRef(id="syllabus_generate", version="0.1.0"),
            usage=TokenUsage(0, 0, 0),
            raw_model_ref="fake://syllabus_generate",
        )

    def _syllabus_optimize(self, request: ModelRequest) -> ModelResponse:
        message = str((request.context.get("untrusted") or {}).get("message") or "")
        current = (request.context.get("untrusted") or {}).get("current_draft") or {}
        if "改标题" in message and isinstance(current, dict) and current.get("nodes"):
            draft = {
                "schema_version": "SyllabusDraftV1",
                "goal": current.get("goal"),
                "title": "改后的课纲",
                "version": current.get("version"),
                "nodes": current.get("nodes"),
                "completion_project": current.get("completion_project"),
            }
            structured = {
                "schema_version": "SyllabusOptimizeV1",
                "updated": True,
                "assistant_message": "",
                "draft": draft,
            }
        else:
            structured = {
                "schema_version": "SyllabusOptimizeV1",
                "updated": False,
                "assistant_message": "这次没有修改课纲预览。",
                "draft": None,
            }
        return ModelResponse(
            structured=structured,
            prompt_ref=PromptRef(id="syllabus_optimize", version="0.1.0"),
            usage=TokenUsage(0, 0, 0),
            raw_model_ref="fake://syllabus_optimize",
        )

    def _profile_summary(self, request: ModelRequest) -> ModelResponse:
        trusted = request.context.get("trusted") or {}
        locale = str(trusted.get("locale") or "zh")
        profile = (request.context.get("untrusted") or {}).get("profile") or {}
        role = str(profile.get("role") or "learner")
        if locale == "en":
            summary = (
                f"The learner role on file is {role}. "
                "This summary only restates facts already stored in the profile."
            )
        else:
            summary = (
                f"画像里已选择的角色是{role}。"
                "这段摘要只转述画像里已经有的事实，不新增技能，也不表示已经掌握。"
            )
        return ModelResponse(
            structured={
                "schema_version": "ProfileSummaryV1",
                "summary": summary,
                "locale": locale,
            },
            prompt_ref=PromptRef(id="profile_summary", version="0.1.0"),
            usage=TokenUsage(0, 0, 0),
            raw_model_ref="fake://profile_summary",
        )

    def _self_check_generate(self, request: ModelRequest) -> ModelResponse:
        nodes = (request.context.get("trusted") or {}).get("nodes") or []
        return ModelResponse(
            structured={
                "items": [
                    f"我能解释并演示：{str(node.get('title') or node.get('node_id') or '学习节点')}"
                    for node in nodes[:10]
                    if isinstance(node, dict)
                ]
            },
            prompt_ref=PromptRef(id="self_check_generate_mvp59", version="1.0.0"),
            usage=TokenUsage(0, 0, 0),
            raw_model_ref="fake://self_check_generate",
        )

    def _learning_feedback(self, request: ModelRequest) -> ModelResponse:
        event = request.context.get("trusted") or {}
        return ModelResponse(
            structured={
                "summary": f"已记录学习结果：{str(event.get('summary') or '学习事件')[:300]}",
                "next_step": str(event.get("next_step") or "继续练习并提交可验证结果"),
            },
            prompt_ref=PromptRef(id="learning_feedback_mvp59", version="1.0.0"),
            usage=TokenUsage(0, 0, 0),
            raw_model_ref="fake://learning_feedback",
        )

    def stream(self, request: ModelRequest) -> Iterator[Any]:
        """Yield visible deltas before the same object ``complete`` returns."""
        from app.application.visible_stream import project_stream

        response = self.complete(request)
        yield from project_stream(request.role, response)


# Protocol structural typing helper for injectors.
def as_model_gateway(gateway: FakeModelGateway) -> ModelGateway:
    return gateway
