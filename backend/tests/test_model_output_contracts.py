from __future__ import annotations

from typing import Literal

import pytest
from pydantic import BaseModel, ConfigDict, ValidationError

from app.contracts.model_outputs import (
    ContractDefinition,
    ContractRef,
    DiagnosticFollowupV1,
    ModelContractMismatch,
    ModelOutputInvalid,
    ModelOutputRuntime,
    ModelOutputTruncated,
    ModelStructuredOutputUnsupported,
    ProfileSummaryV1,
    ProviderCapabilities,
    SyllabusDraftV1,
    SyllabusGenerateUnableV1,
    SyllabusGenerateV1,
    TeachingDecisionV1,
    build_default_registry,
    schema_hash_for,
)


def _syllabus_payload() -> dict[str, object]:
    return {
        "schema_version": "SyllabusDraftV1",
        "title": "Python 入门",
        "nodes": [
            {
                "node_id": "n1",
                "order": 1,
                "title": "从例子开始",
                "lesson_script": (
                    "这一节通过一个足够长的例子说明输入、输出以及如何判断结果是否正确，"
                    "并继续练习修改代码、观察变化、记录验证步骤和解释原因。"
                ),
            }
        ],
        "completion_project": "独立完成一个小练习，并写下你如何验证结果是否正确。",
    }


def test_default_registry_has_immutable_schema_hashes() -> None:
    registry = build_default_registry()
    definition = registry.resolve("SyllabusDraft", "1")

    assert definition.schema_hash == schema_hash_for(SyllabusDraftV1)
    assert definition.pinned_ref.schema_hash == definition.schema_hash
    with pytest.raises(ValueError):
        definition.pinned_ref.id = "changed"


def test_default_registry_schema_hash_snapshot() -> None:
    expected = {
        "DiagnosticFollowup": "68e7659b0be15bc9ab834d405a27b8586cd0667dc80346019399bda0f445418d",
        "SyllabusDraft": "17b758aeac3b8528196322d469799c96a2f54b8c460e0944e2e684469be22867",
        "SyllabusUnable": "9a879cd51d1036d2e5beec62a0d7b910db5b516ee15c660b147444a7f469f0bf",
        "SyllabusGenerate": "6eccd9ebe84dd7d7cfc3567579462962399cad4174cd107f329f33b1e994647b",
        "SyllabusOptimize": "01aacbbfa75c70acf4ee6b2205db9516c2101b39c088e29e4af9a0fdcd265768",
        "ProfileChatReply": "afa384e471fb5ad44d642d9af714c661ea6d9f09986670c43d85d3d6a8282dfd",
        "ProfileSummary": "4008a07c34a63dd9c632269cd91605cdd64d8c207991a9e0a02df770b69d02bb",
        "TeachingDecision": "967d8a09860d0aeb8c0422e6409ff44af2684f684a1c3948f1484647baa38635",
        "TeachingReply": "dcaa519c4d2dbf88729f7289a7346c61204befb766a6e5aee1924a1d624854ca",
    }
    actual = {
        definition.ref.id: definition.schema_hash
        for definition in build_default_registry().all()
    }
    assert actual == expected


def test_registry_rejects_pinned_hash_mismatch() -> None:
    registry = build_default_registry()
    with pytest.raises(ModelContractMismatch):
        registry.resolve(ContractRef(id="SyllabusDraft", version="1", schema_hash="0" * 64))


def test_diagnostic_contract_rejects_extra_and_multiple_questions() -> None:
    with pytest.raises(ValidationError):
        DiagnosticFollowupV1(
            schema_version="DiagnosticFollowupV1",
            question="第一个问题？第二个问题？",
        )
    with pytest.raises(ValidationError):
        DiagnosticFollowupV1.model_validate(
            {
                "schema_version": "DiagnosticFollowupV1",
                "question": "请举一个具体例子？",
                "nodes": [],
            }
        )


def test_syllabus_contract_requires_contiguous_unique_nodes() -> None:
    payload = _syllabus_payload()
    payload["nodes"] = [
        {
            "node_id": "n1",
            "order": 2,
            "title": "从例子开始",
            "lesson_script": (
                "这一节通过一个足够长的例子说明输入、输出以及如何判断结果是否正确，"
                "并继续练习修改代码、观察变化、记录验证步骤和解释原因。"
            ),
        }
    ]
    with pytest.raises(ValidationError):
        SyllabusDraftV1.model_validate(payload)


def test_syllabus_generate_contract_discriminates_draft_and_unable() -> None:
    draft = SyllabusGenerateV1.model_validate(
        {"result_type": "draft", **_syllabus_payload()}
    )
    assert draft.root.result_type == "draft"
    assert draft.root.as_draft().title == "Python 入门"

    unable = SyllabusGenerateV1.model_validate(
        {
            "result_type": "unable",
            "schema_version": "SyllabusUnableV1",
            "unable_to_draft": True,
            "reason_code": "no_learning_topic",
        }
    )
    assert isinstance(unable.root, SyllabusGenerateUnableV1)

    with pytest.raises(ValidationError):
        SyllabusGenerateV1.model_validate(
            {"result_type": "unable", **_syllabus_payload()}
        )


def test_profile_summary_requires_locale_language() -> None:
    with pytest.raises(ValidationError):
        ProfileSummaryV1(
            schema_version="ProfileSummaryV1",
            summary="This is an English summary with enough characters.",
            locale="zh",
        )


def test_teaching_decision_requires_dial_to_match_intensity() -> None:
    with pytest.raises(ValidationError):
        TeachingDecisionV1(
            decision_id="d1",
            action="ask_question",
            script_level="L0",
            intensity="hint",
            dial=1.0,
        )


def test_runtime_strict_schema_compilation_and_validation() -> None:
    registry = build_default_registry()
    definition = registry.resolve("SyllabusDraft", "1")
    capabilities = ProviderCapabilities(strict_json_schema=True)
    response_format = definition.compile_response_format(capabilities)

    assert response_format == {
        "type": "json_schema",
        "json_schema": {
            "name": "SyllabusDraft",
            "schema": definition.schema(),
            "strict": True,
        },
    }
    validated = ModelOutputRuntime().decode_and_validate(definition, _syllabus_payload())
    assert isinstance(validated.value, SyllabusDraftV1)
    assert validated.value.title == "Python 入门"
    assert validated.model_dump()["nodes"][0]["order"] == 1


def test_registry_exposes_explicit_json_object_variant() -> None:
    registry = build_default_registry()
    definition = registry.resolve("DiagnosticFollowup", "1.json_object")

    assert definition.enforcement == "json_object"
    assert definition.compile_response_format(ProviderCapabilities(json_object=True)) == {
        "type": "json_object"
    }
    with pytest.raises(ModelStructuredOutputUnsupported):
        definition.compile_response_format(ProviderCapabilities(strict_json_schema=True))


def test_syllabus_generate_runtime_uses_discriminator_schema() -> None:
    definition = build_default_registry().resolve("SyllabusGenerate", "1")
    assert definition.schema()["discriminator"]["propertyName"] == "result_type"
    validated = ModelOutputRuntime().decode_and_validate(
        definition,
        {
            "result_type": "unable",
            "schema_version": "SyllabusUnableV1",
            "unable_to_draft": True,
            "reason_code": "no_learning_topic",
        },
    )
    assert isinstance(validated.value, SyllabusGenerateV1)
    assert isinstance(validated.value.root, SyllabusGenerateUnableV1)


def test_runtime_accepts_json_object_only_when_contract_allows_it() -> None:
    registry = build_default_registry()
    definition = registry.resolve("DiagnosticFollowup", "1")
    downgraded = ContractDefinition(
        ref=definition.ref,
        model=definition.model,
        enforcement="json_object",
    )
    assert downgraded.compile_response_format(ProviderCapabilities(json_object=True)) == {
        "type": "json_object"
    }
    with pytest.raises(ModelStructuredOutputUnsupported):
        definition.compile_response_format(ProviderCapabilities(json_object=True))


def test_runtime_errors_are_typed_and_do_not_include_raw_payload() -> None:
    definition = build_default_registry().resolve("DiagnosticFollowup", "1")
    runtime = ModelOutputRuntime()
    with pytest.raises(ModelOutputInvalid) as invalid:
        runtime.decode_and_validate(definition, "not-json secret-user-content")
    assert "secret-user-content" not in str(invalid.value)

    with pytest.raises(ModelOutputTruncated):
        runtime.decode_and_validate(
            definition,
            {"schema_version": "DiagnosticFollowupV1", "question": "x"},
            finish_reason="length",
        )

    with pytest.raises(ModelContractMismatch) as mismatch:
        runtime.decode_and_validate(
            definition,
            {"schema_version": "DiagnosticFollowupV1", "question": "x", "extra": "secret"},
        )
    assert "secret" not in str(mismatch.value)


def test_text_contract_is_extensible_without_provider_schema() -> None:
    class TextEnvelope(BaseModel):
        model_config = ConfigDict(extra="forbid")

        text: str
        format: Literal["text/plain"]

    definition = ContractDefinition(
        ref=ContractRef(id="TextEnvelope", version="1"),
        model=TextEnvelope,
        format_kind="text",
        enforcement="none",
        streaming_safe=True,
    )
    runtime = ModelOutputRuntime()
    assert definition.compile_response_format(ProviderCapabilities(text=True)) is None
    output = runtime.decode_and_validate(
        definition,
        {"text": "hello", "format": "text/plain"},
    )
    assert isinstance(output.value, TextEnvelope)
    assert output.value.text == "hello"
