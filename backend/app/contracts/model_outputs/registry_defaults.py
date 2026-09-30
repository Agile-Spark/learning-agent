"""Default first-party model output contract registry."""

from __future__ import annotations

from .classroom import TeachingDecisionV1, TeachingReplyV1
from .definitions import ContractDefinition
from .diagnostic import DiagnosticFollowupV1
from .goal_clarify import GoalClarifyReplyV1
from .learning import LearningFeedbackV1, SelfCheckGenerateV1
from .profile import ProfileChatReplyV1, ProfileSummaryV1
from .refs import ContractRef
from .registry import ContractRegistry
from .syllabus import (
    SyllabusDraftV1,
    SyllabusGenerateV1,
    SyllabusOptimizeV1,
    SyllabusUnableV1,
)


def build_default_registry() -> ContractRegistry:
    definitions = (
        ContractDefinition(ContractRef(id="GoalClarifyReply", version="1"), GoalClarifyReplyV1),
        ContractDefinition(ContractRef(id="SelfCheckGenerate", version="1"), SelfCheckGenerateV1),
        ContractDefinition(ContractRef(id="LearningFeedback", version="1"), LearningFeedbackV1),
        ContractDefinition(ContractRef(id="DiagnosticFollowup", version="1"), DiagnosticFollowupV1),
        ContractDefinition(ContractRef(id="SyllabusDraft", version="1"), SyllabusDraftV1),
        ContractDefinition(ContractRef(id="SyllabusUnable", version="1"), SyllabusUnableV1),
        ContractDefinition(ContractRef(id="SyllabusGenerate", version="1"), SyllabusGenerateV1),
        ContractDefinition(ContractRef(id="SyllabusOptimize", version="1"), SyllabusOptimizeV1),
        ContractDefinition(ContractRef(id="ProfileChatReply", version="1"), ProfileChatReplyV1),
        ContractDefinition(ContractRef(id="ProfileSummary", version="1"), ProfileSummaryV1),
        ContractDefinition(ContractRef(id="TeachingDecision", version="1"), TeachingDecisionV1),
        ContractDefinition(ContractRef(id="TeachingReply", version="1"), TeachingReplyV1),
    )
    variants = tuple(
        ContractDefinition(
            ContractRef(
                id=definition.ref.id,
                version=f"{definition.ref.version}.json_object",
                schema_hash=definition.ref.schema_hash,
            ),
            definition.model,
            format_kind=definition.format_kind,
            enforcement="json_object",
            streaming_safe=definition.streaming_safe,
            repairable=definition.repairable,
        )
        for definition in definitions
        if definition.format_kind == "structured_json" and definition.enforcement == "strict"
    )
    return ContractRegistry((*definitions, *variants))


default_registry = build_default_registry()
