"""GraphOrchestrator adapter over classroom subgraph + ModelGateway."""

from __future__ import annotations

from typing import Any

from app.adapters.langgraph.classroom_subgraph import run_classroom_decide_subgraph
from app.adapters.llm.factory import get_model_gateway
from app.adapters.llm.fake_model import FakeModelGateway
from app.adapters.llm.prompt_registry import prompt_ref_for
from app.application.visible_stream import consume_model
from app.contracts.model_outputs import ContractRef, TeachingReplyV1
from app.domain.classroom.reply_context import (
    assemble_reply_context,
    build_reference_preview,
)
from app.ports.graph_orchestrator import (
    DecideRequest,
    DecideResult,
    ReplyRequest,
    ReplyResult,
)
from app.ports.model_gateway import ModelGateway, ModelRequest, TokenUsage


class ClassroomGraphOrchestrator:
    """Port implementation: decide via subgraph; reply via ModelGateway only."""

    def __init__(self, model: ModelGateway | None = None) -> None:
        # T-AI-1: default from factory (live/fake by env). Tests inject Fake explicitly.
        self._model: ModelGateway = model if model is not None else get_model_gateway()

    def decide(self, request: DecideRequest) -> DecideResult:
        return run_classroom_decide_subgraph(
            model=self._model,
            script_excerpt=request.script_excerpt,
            user_message=request.user_message,
            learner_summary=request.learner_summary,
            graph_state_snapshot=request.graph_state_snapshot,
            model_policy_ref=request.model_policy_ref,
        )

    def reply(self, request: ReplyRequest) -> ReplyResult:
        committed = request.committed_decision
        user_message = (request.user_message or "").strip()
        if not user_message:
            raise ValueError(
                "ReplyRequest.user_message is required for teaching_reply (N-01)"
            )

        assembled = assemble_reply_context(
            user_message=user_message,
            recent_turns=request.recent_turns_truncated,
            assembly_failed=request.recent_turns_assembly_failed,
            degrade_reason=request.recent_turns_degrade_reason,
        )
        context = assembled.partitions(
            trusted_curriculum={"script_excerpt": request.script_excerpt.to_dict()},
            committed_decision=committed.to_dict(),
            graph_state=request.graph_state_snapshot,
            learner_summary=request.learner_summary,
        )
        context_meta: dict[str, Any] = {
            **assembled.meta.to_dict(),
            "reference_preview": build_reference_preview(
                assembled.recent_turns_truncated
            ),
            "prompt_ref": prompt_ref_for("teaching_reply").to_dict(),
            "model_policy_ref": request.model_policy_ref,
        }

        response = consume_model(
            self._model,
            ModelRequest(
                role="teaching_reply",
                prompt_ref=prompt_ref_for("teaching_reply"),
                context=context,
                model_policy_ref=request.model_policy_ref,
                timeout_ms=None,
                max_output_tokens=None,
                max_retries=None,
                fallback_model_policy_ref=None,
                max_cost_usd_per_request=None,
                output_contract_ref=ContractRef(id="TeachingReply", version="1"),
                streaming_mode="validated_projection",
            )
        )
        # Reply must not rewrite committed intensity / dial / proposed_transition.
        from app.domain.classroom.dial_policy import assert_reply_respects_committed

        reply = TeachingReplyV1.model_validate(response.structured)
        structured = reply.model_dump(mode="python")
        assert_reply_respects_committed(
            committed_intensity=committed.intensity,
            committed_dial=committed.dial,
            committed_proposed_transition=committed.proposed_transition,
            reply_structured=structured,
        )
        grounded = reply.grounded_node_id
        expected = str(request.script_excerpt.node_id)
        if grounded and expected and grounded != expected:
            raise ValueError("reply grounded_node_id does not match the current node")
        message = reply.assistant_message
        return ReplyResult(
            assistant_message=message,
            content_format=reply.content_format,
            prompt_ref=response.prompt_ref,
            usage=response.usage or TokenUsage(0, 0, 0),
            context_meta=context_meta,
        )


_default_orchestrator: ClassroomGraphOrchestrator | None = None


def get_graph_orchestrator() -> ClassroomGraphOrchestrator:
    global _default_orchestrator
    if _default_orchestrator is None:
        _default_orchestrator = ClassroomGraphOrchestrator()
    return _default_orchestrator


def reset_graph_orchestrator_for_tests(
    orchestrator: ClassroomGraphOrchestrator | None = None,
) -> ClassroomGraphOrchestrator:
    """Reset process orchestrator. Default injects Fake so CI never hits live LLM."""
    global _default_orchestrator
    _default_orchestrator = orchestrator or ClassroomGraphOrchestrator(
        FakeModelGateway()
    )
    return _default_orchestrator
