"""Default first-party model output contract registry."""

from __future__ import annotations

from .classroom import TeachingDecisionV1, TeachingReplyV1
from .definitions import ContractDefinition
from .diagnostic import DiagnosticFollowupV1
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
    return ContractRegistry(
        (
            ContractDefinition(
                ContractRef(id="DiagnosticFollowup", version="1"), DiagnosticFollowupV1
            ),
            ContractDefinition(
                ContractRef(id="SyllabusDraft", version="1"), SyllabusDraftV1
            ),
            ContractDefinition(
                ContractRef(id="SyllabusUnable", version="1"), SyllabusUnableV1
            ),
            ContractDefinition(
                ContractRef(id="SyllabusGenerate", version="1"), SyllabusGenerateV1
            ),
            ContractDefinition(
                ContractRef(id="SyllabusOptimize", version="1"), SyllabusOptimizeV1
            ),
            ContractDefinition(
                ContractRef(id="ProfileChatReply", version="1"), ProfileChatReplyV1
            ),
            ContractDefinition(
                ContractRef(id="ProfileSummary", version="1"), ProfileSummaryV1
            ),
            ContractDefinition(
                ContractRef(id="TeachingDecision", version="1"), TeachingDecisionV1
            ),
            ContractDefinition(
                ContractRef(id="TeachingReply", version="1"), TeachingReplyV1
            ),
        )
    )


default_registry = build_default_registry()
