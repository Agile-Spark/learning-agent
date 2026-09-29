from __future__ import annotations

from app.adapters.llm.fake_model import FakeModelGateway
from app.adapters.llm.recorded_model import RecordedModelGateway
from app.application.model_call import call_json_role
from app.contracts.model_outputs import ContractRef, SyllabusGenerateV1
from app.core.config import Settings
from app.core.errors import AppError
from app.ports.model_gateway import ModelRequest, ModelResponse, PromptRef, TokenUsage


def _request(contract_id: str, version: str = "1") -> ModelRequest:
    return ModelRequest(
        role="diagnostic_followup",
        prompt_ref=PromptRef(id="diagnostic_followup", version="0.1.0"),
        context={"trusted": {"followup_ordinal": 1}},
        model_policy_ref="diagnostic_followup_v0_fake",
        output_contract_ref=ContractRef(id=contract_id, version=version),
    )


def test_fake_gateway_returns_validated_output_when_requested() -> None:
    response = FakeModelGateway().complete(_request("DiagnosticFollowup"))

    assert response.validated_output is not None
    assert response.output_contract_ref is not None
    assert response.output_contract_ref.id == "DiagnosticFollowup"
    assert response.validated_output.value.question


def test_fake_gateway_validates_both_syllabus_generation_branches() -> None:
    gateway = FakeModelGateway()
    request = ModelRequest(
        role="syllabus_generate",
        prompt_ref=PromptRef(id="syllabus_generate", version="0.1.0"),
        context={"untrusted": {"turns": [{"answer": "学习 Python"}]}},
        model_policy_ref="syllabus_generate_v0_fake",
        output_contract_ref=ContractRef(id="SyllabusGenerate", version="1"),
    )

    response = gateway.complete(request)
    assert response.validated_output is not None
    assert isinstance(response.validated_output.value, SyllabusGenerateV1)
    assert response.structured["result_type"] == "draft"

    request.context = {"untrusted": {"turns": [{"answer": "NO_TOPIC"}]}}
    unable = gateway.complete(request)
    assert unable.structured["result_type"] == "unable"


def test_recorded_gateway_uses_the_same_contract_runtime() -> None:
    gateway = RecordedModelGateway(
        {
            ("fixture", 0): {
                "structured": {
                    "schema_version": "DiagnosticFollowupV1",
                    "question": "请举一个具体例子？",
                }
            }
        }
    )
    request = _request("DiagnosticFollowup")
    request.context["fixture_id"] = "fixture"

    response = gateway.complete(request)

    assert response.validated_output is not None
    assert response.structured["question"] == "请举一个具体例子？"


def test_contract_mismatch_gets_one_bounded_repair_call() -> None:
    gateway = RecordedModelGateway(
        {
            ("repair", 0): {
                "structured": {
                    "schema_version": "DiagnosticFollowupV1",
                    "question": "请举一个具体例子？",
                    "unexpected": "field",
                }
            },
            ("repair", 1): {
                "structured": {
                    "schema_version": "DiagnosticFollowupV1",
                    "question": "请再描述一个输入和输出的例子？",
                }
            },
        }
    )
    settings = Settings(
        app_env="test",
        model_gateway_mode="recorded",
        model_max_cost_usd_per_request=0.25,
    )
    gate_calls: list[str] = []

    question = call_json_role(
        role="diagnostic_followup",
        context={"fixture_id": "repair", "trusted": {"followup_ordinal": 1}},
        contract_ref=ContractRef(id="DiagnosticFollowup", version="1"),
        timeout_ms=10_000,
        max_output_tokens=256,
        gateway=gateway,
        settings=settings,
        before_external_call=lambda: gate_calls.append("allowed"),
    )

    assert question["question"] == "请再描述一个输入和输出的例子？"
    assert gate_calls == ["allowed", "allowed"]


def test_repair_reuses_request_budget_identity_and_explicit_policy() -> None:
    class Gateway:
        def __init__(self) -> None:
            self.requests: list[ModelRequest] = []

        def complete(self, request: ModelRequest) -> ModelResponse:
            self.requests.append(request)
            if len(self.requests) == 1:
                raise AppError(
                    code="MODEL_CONTRACT_MISMATCH",
                    message="fixture contract mismatch",
                    status_code=502,
                    details={},
                )
            return ModelResponse(
                structured={
                    "schema_version": "DiagnosticFollowupV1",
                    "question": "修复后的问题？",
                },
                prompt_ref=request.prompt_ref,
                usage=TokenUsage(1, 1, 2),
            )

    gateway = Gateway()
    settings = Settings(
        app_env="test",
        model_gateway_mode="recorded",
        model_max_cost_usd_per_request=0.25,
    )

    question = call_json_role(
        role="diagnostic_followup",
        context={"trusted": {"followup_ordinal": 1}},
        contract_ref=ContractRef(id="DiagnosticFollowup", version="1"),
        timeout_ms=10_000,
        max_output_tokens=256,
        gateway=gateway,
        settings=settings,
    )

    assert question["question"] == "修复后的问题？"
    assert len(gateway.requests) == 2
    assert gateway.requests[0].request_id == gateway.requests[1].request_id
    assert gateway.requests[0].fallback_model_policy_ref is None
    assert gateway.requests[1].fallback_model_policy_ref == "structured_output_recovery_v1"
    assert gateway.requests[0].max_cost_usd_per_request == 0.25
    assert gateway.requests[1].max_cost_usd_per_request == 0.25


def test_repair_gate_denial_prevents_second_external_call() -> None:
    class Gateway:
        def __init__(self) -> None:
            self.calls = 0

        def complete(self, request: ModelRequest) -> ModelResponse:
            self.calls += 1
            if self.calls == 1:
                raise AppError(
                    code="MODEL_CONTRACT_MISMATCH",
                    message="fixture contract mismatch",
                    status_code=502,
                )
            return ModelResponse(
                structured={
                    "schema_version": "DiagnosticFollowupV1",
                    "question": "bad",
                    "unexpected": "field",
                },
                prompt_ref=request.prompt_ref,
                usage=TokenUsage(1, 1, 2),
            )

    gateway = Gateway()
    gate_calls = 0

    def deny_on_repair() -> None:
        nonlocal gate_calls
        gate_calls += 1
        if gate_calls == 2:
            raise AppError(
                code="CONFLICT_REJECT",
                message="run cancellation observed before model call",
                status_code=409,
            )

    settings = Settings(app_env="test", model_gateway_mode="recorded")
    try:
        call_json_role(
            role="diagnostic_followup",
            context={"trusted": {"followup_ordinal": 1}},
            contract_ref=ContractRef(id="DiagnosticFollowup", version="1"),
            timeout_ms=10_000,
            max_output_tokens=256,
            gateway=gateway,
            settings=settings,
            before_external_call=deny_on_repair,
        )
    except AppError as exc:
        assert exc.code == "CONFLICT_REJECT"
    else:
        raise AssertionError("repair gate should reject the second dispatch")
    assert gate_calls == 2
    assert gateway.calls == 1
