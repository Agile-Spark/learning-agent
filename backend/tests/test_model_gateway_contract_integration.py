from __future__ import annotations

import httpx
import pytest

from app.adapters.llm.fake_model import FakeModelGateway
from app.adapters.llm.openai_compatible import OpenAICompatibleModelGateway
from app.adapters.llm.recorded_model import RecordedModelGateway
from app.application.model_call import call_json_role
from app.contracts.model_outputs import ContractRef, SyllabusGenerateV1
from app.core.config import Settings
from app.core.errors import AppError
from app.ports.model_gateway import ModelRequest, PromptRef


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


def test_live_gateway_fails_closed_when_strict_schema_is_not_supported() -> None:
    called = False

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(500)

    settings = Settings(
        app_env="local",
        model_gateway_mode="live",
        model_api_key="sk-test-not-a-real-key-for-unit",
        model_base_url="https://api.deepseek.com",
        model_name="deepseek-chat",
        model_max_retries=0,
    )
    gateway = OpenAICompatibleModelGateway(
        settings=settings,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    with pytest.raises(AppError) as exc_info:
        gateway.complete(_request("DiagnosticFollowup"))

    assert exc_info.value.code == "MODEL_STRUCTURED_OUTPUT_UNSUPPORTED"
    assert called is False


def test_live_gateway_sends_schema_when_strict_capability_is_declared() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        import json

        seen["body"] = json.loads(request.content.decode())
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl_contract",
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "content": json.dumps(
                                {
                                    "schema_version": "DiagnosticFollowupV1",
                                    "question": "请举一个具体例子？",
                                }
                            )
                        },
                    }
                ],
                "usage": {"prompt_tokens": 1, "completion_tokens": 2, "total_tokens": 3},
            },
        )

    settings = Settings(
        app_env="local",
        model_gateway_mode="live",
        model_api_key="sk-test-not-a-real-key-for-unit",
        model_base_url="https://api.example.invalid/v1",
        model_name="unit-model",
        model_strict_json_schema=True,
        model_json_object=False,
        model_max_retries=0,
    )
    gateway = OpenAICompatibleModelGateway(
        settings=settings,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    response = gateway.complete(_request("DiagnosticFollowup"))

    assert response.validated_output is not None
    body = seen["body"]
    assert isinstance(body, dict)
    assert body["response_format"]["type"] == "json_schema"
    assert body["response_format"]["json_schema"]["strict"] is True


def test_live_stream_validates_structured_terminal_output() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        import json

        prefix = '{"schema_version":"DiagnosticFollowupV1","question":"请举'
        chunks = [
            {"choices": [{"delta": {"content": prefix}}]},
            {"choices": [{"delta": {"content": "一个具体例子？\"}"}, "finish_reason": "stop"}]},
            {"choices": [{"delta": {}, "finish_reason": "stop"}]},
        ]
        body = "".join(f"data: {json.dumps(chunk)}\n\n" for chunk in chunks) + "data: [DONE]\n\n"
        return httpx.Response(200, content=body.encode())

    settings = Settings(
        app_env="local",
        model_gateway_mode="live",
        model_api_key="sk-test-not-a-real-key-for-unit",
        model_base_url="https://api.example.invalid/v1",
        model_name="unit-model",
        model_strict_json_schema=True,
        model_streaming_structured=True,
        model_max_retries=0,
    )
    gateway = OpenAICompatibleModelGateway(
        settings=settings,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    items = list(gateway.stream(_request("DiagnosticFollowup")))
    response = items[-1]
    assert response.validated_output is not None
    assert response.validated_output.value.question == "请举一个具体例子？"


def test_live_stream_fails_closed_without_streaming_capability() -> None:
    called = False

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(500)

    settings = Settings(
        app_env="local",
        model_gateway_mode="live",
        model_api_key="sk-test-not-a-real-key-for-unit",
        model_base_url="https://api.example.invalid/v1",
        model_name="unit-model",
        model_strict_json_schema=True,
        model_streaming_structured=False,
        model_max_retries=0,
    )
    gateway = OpenAICompatibleModelGateway(
        settings=settings,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    with pytest.raises(AppError) as exc_info:
        list(gateway.stream(_request("DiagnosticFollowup")))
    assert exc_info.value.code == "MODEL_STRUCTURED_OUTPUT_UNSUPPORTED"
    assert called is False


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
    settings = Settings(app_env="test", model_gateway_mode="recorded")

    question = call_json_role(
        role="diagnostic_followup",
        context={"fixture_id": "repair", "trusted": {"followup_ordinal": 1}},
        contract_ref=ContractRef(id="DiagnosticFollowup", version="1"),
        timeout_ms=10_000,
        max_output_tokens=256,
        gateway=gateway,
        settings=settings,
    )

    assert question["question"] == "请再描述一个输入和输出的例子？"
