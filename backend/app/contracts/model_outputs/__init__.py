"""Provider-independent, versioned contracts for model outputs."""

from .classroom import TeachingDecisionV1, TeachingReplyV1
from .definitions import ContractDefinition, canonical_schema, schema_hash_for
from .diagnostic import DiagnosticFollowupV1
from .errors import (
    ModelContractMismatch,
    ModelOutputError,
    ModelOutputInvalid,
    ModelOutputTruncated,
    ModelRepairExhausted,
    ModelStructuredOutputUnsupported,
    UnknownModelContract,
)
from .goal_clarify import GoalClarifyReplyV1
from .learning import LearningFeedbackV1, SelfCheckGenerateV1
from .profile import ProfileChatReplyV1, ProfileSummaryV1, SuggestedProfileUpdatesV1
from .refs import ContractRef, Enforcement, FormatKind, ProviderCapabilities
from .registry import ContractRegistry
from .registry_defaults import build_default_registry, default_registry
from .runtime import (
    ModelOutputRuntime,
    ValidatedOutput,
    compile_response_format,
    decode_and_validate,
    default_runtime,
)
from .syllabus import (
    SyllabusDraftV1,
    SyllabusGenerateDraftV1,
    SyllabusGenerateUnableV1,
    SyllabusGenerateV1,
    SyllabusNodeV1,
    SyllabusOptimizeV1,
    SyllabusUnableV1,
)

__all__ = [
    "ContractDefinition",
    "ContractRef",
    "ContractRegistry",
    "DiagnosticFollowupV1",
    "Enforcement",
    "FormatKind",
    "GoalClarifyReplyV1",
    "LearningFeedbackV1",
    "SelfCheckGenerateV1",
    "ModelContractMismatch",
    "ModelOutputError",
    "ModelOutputInvalid",
    "ModelOutputRuntime",
    "ModelOutputTruncated",
    "ModelRepairExhausted",
    "ModelStructuredOutputUnsupported",
    "ProfileChatReplyV1",
    "ProfileSummaryV1",
    "ProviderCapabilities",
    "SyllabusDraftV1",
    "SyllabusGenerateDraftV1",
    "SyllabusGenerateUnableV1",
    "SyllabusGenerateV1",
    "SyllabusNodeV1",
    "SyllabusOptimizeV1",
    "SyllabusUnableV1",
    "SuggestedProfileUpdatesV1",
    "TeachingDecisionV1",
    "TeachingReplyV1",
    "UnknownModelContract",
    "ValidatedOutput",
    "build_default_registry",
    "canonical_schema",
    "compile_response_format",
    "decode_and_validate",
    "default_registry",
    "default_runtime",
    "schema_hash_for",
]
