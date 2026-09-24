"""T-AI-1: ModelGateway factory + OpenAI-compatible live skeleton tests."""

from __future__ import annotations

import json
from collections.abc import Generator
from typing import Any

import httpx
import pytest

from app.adapters.llm.factory import (
    build_model_gateway,
    clear_model_gateway_cache,
    get_model_gateway,
    reset_model_gateway_for_tests,
)
from app.adapters.llm.fake_model import FakeModelGateway
from app.adapters.llm.openai_compatible import OpenAICompatibleModelGateway
from app.adapters.llm.prompt_registry import policy_ref_for, prompt_ref_for
from app.adapters.llm.wiring import build_profile_chat_request, teaching_policy_ref
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.ports.model_gateway import ModelRequest, PromptRef


@pytest.fixture
def clear_settings(monkeypatch: pytest.MonkeyPatch) -> Generator[None, None, None]:
    get_settings.cache_clear()
    clear_model_gateway_cache()
    yield
    get_settings.cache_clear()
    clear_model_gateway_cache()


def test_fake_mode_gateway_is_fake(
    monkeypatch: pytest.MonkeyPatch, clear_settings: None
) -> None:
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("MODEL_GATEWAY_MODE", "fake")
    get_settings.cache_clear()
    clear_model_gateway_cache()
    gw = build_model_gateway()
    assert isinstance(gw, FakeModelGateway)


def test_fake_profile_chat_complete(
    monkeypatch: pytest.MonkeyPatch, clear_settings: None
) -> None:
    monkeypatch.setenv("MODEL_GATEWAY_MODE", "fake")
    get_settings.cache_clear()
    gw = FakeModelGateway()
    resp = gw.complete(
        ModelRequest(
            role="profile_chat",
            prompt_ref=prompt_ref_for("profile_chat"),
            context={
                "untrusted_user": {"message": "I use Python and FastAPI"},
                "learner_summary": {"role_label": "后端开发者"},
            },
            model_policy_ref=policy_ref_for("profile_chat", "fake"),
        )
    )
    assert "assistant_message" in resp.structured
    assert resp.structured["assistant_message"].startswith("[fake]")
    assert resp.usage is not None
    suggested = resp.structured.get("suggested_profile_updates")
    assert isinstance(suggested, dict)
    assert suggested.get("schema_version") == "SuggestedProfileUpdatesV1"


def test_fake_teaching_decision_still_green() -> None:
    gw = FakeModelGateway()
    resp = gw.complete(
        ModelRequest(
            role="teaching_decision",
            prompt_ref=prompt_ref_for("teaching_decision"),
            context={
                "untrusted_user": {"message": None},
                "trusted_curriculum": {
                    "script_excerpt": {"active_level": "L0", "levels": {"L0": "hi"}}
                },
            },
            model_policy_ref="teaching_decision_v0_fake",
        )
    )
    assert "FAKE_OPENING" in resp.structured["reason_codes"]


def test_live_missing_config_raises_model_config_missing(
    monkeypatch: pytest.MonkeyPatch, clear_settings: None
) -> None:
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("MODEL_GATEWAY_MODE", "live")
    monkeypatch.delenv("MODEL_API_KEY", raising=False)
    monkeypatch.delenv("MODEL_BASE_URL", raising=False)
    monkeypatch.delenv("MODEL_NAME", raising=False)
    # Ensure no values from process .env leak via Settings env_file — override empty.
    monkeypatch.setenv("MODEL_API_KEY", "")
    monkeypatch.setenv("MODEL_BASE_URL", "")
    monkeypatch.setenv("MODEL_NAME", "")
    get_settings.cache_clear()
    clear_model_gateway_cache()

    settings = Settings(
        app_env="local",
        model_gateway_mode="live",
        model_api_key="",
        model_base_url="",
        model_name="",
    )
    gw = OpenAICompatibleModelGateway(settings=settings)
    with pytest.raises(AppError) as exc_info:
        gw.complete(
            ModelRequest(
                role="profile_chat",
                prompt_ref=PromptRef(id="profile_chat", version="0.2.0"),
                context={"untrusted_user": {"message": "hi"}},
                model_policy_ref="profile_chat_v0_live",
            )
        )
    err = exc_info.value
    assert err.code == "MODEL_CONFIG_MISSING"
    assert err.status_code == 503
    assert "MODEL_API_KEY" in err.details["missing_fields"]
    assert "MODEL_BASE_URL" in err.details["missing_fields"]
    assert "MODEL_NAME" in err.details["missing_fields"]
    assert err.details.get("surface") == "profile_chat"
    assert err.details.get("role") == "profile_chat"


def test_live_placeholder_key_is_config_missing(
    monkeypatch: pytest.MonkeyPatch, clear_settings: None
) -> None:
    settings = Settings(
        app_env="local",
        model_gateway_mode="live",
        model_api_key="replace-me-via-secret-store",
        model_base_url="https://api.openai.com/v1",
        model_name="gpt-test",
    )
    gw = OpenAICompatibleModelGateway(settings=settings)
    with pytest.raises(AppError) as exc_info:
        gw.complete(
            ModelRequest(
                role="teaching_decision",
                prompt_ref=prompt_ref_for("teaching_decision"),
                context={"untrusted_user": {"message": "x"}},
                model_policy_ref="teaching_decision_v0_live",
            )
        )
    assert exc_info.value.code == "MODEL_CONFIG_MISSING"
    assert "MODEL_API_KEY" in exc_info.value.details["missing_fields"]
    assert exc_info.value.details.get("surface") == "classroom"


def test_live_never_falls_back_to_fake_on_missing_config(
    monkeypatch: pytest.MonkeyPatch, clear_settings: None
) -> None:
    """Factory must return live adapter; complete must fail — not FakeModelGateway."""
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("MODEL_GATEWAY_MODE", "live")
    get_settings.cache_clear()
    clear_model_gateway_cache()
    settings = Settings(
        app_env="development",
        model_gateway_mode="live",
        model_api_key=None,
        model_base_url=None,
        model_name=None,
    )
    gw = build_model_gateway(settings=settings)
    assert isinstance(gw, OpenAICompatibleModelGateway)
    assert not isinstance(gw, FakeModelGateway)
    with pytest.raises(AppError) as exc_info:
        gw.complete(
            ModelRequest(
                role="teaching_reply",
                prompt_ref=prompt_ref_for("teaching_reply"),
                context={"committed_decision": {"intensity": "hint", "dial": 0.5}},
                model_policy_ref="teaching_reply_v0_live",
            )
        )
    assert exc_info.value.code == "MODEL_CONFIG_MISSING"


def test_production_rejects_fake_mode(clear_settings: None) -> None:
    with pytest.raises(ValueError, match="MODEL_GATEWAY_MODE=fake"):
        Settings(app_env="production", model_gateway_mode="fake")


def test_app_env_test_defaults_to_fake(clear_settings: None) -> None:
    settings = Settings(app_env="test", model_gateway_mode=None)
    assert settings.effective_model_gateway_mode == "fake"


def test_app_env_local_defaults_to_live(clear_settings: None) -> None:
    settings = Settings(app_env="local", model_gateway_mode=None)
    assert settings.effective_model_gateway_mode == "live"


def test_openai_compatible_parses_json_response(
    monkeypatch: pytest.MonkeyPatch, clear_settings: None
) -> None:
    settings = Settings(
        app_env="local",
        model_gateway_mode="live",
        model_api_key="sk-test-not-a-real-key-for-unit",
        model_base_url="https://example.invalid/v1",
        model_name="unit-model",
        model_max_retries=0,
    )

    def handler(request: httpx.Request) -> httpx.Response:
        body = {
            "id": "chatcmpl_unit",
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": json.dumps(
                            {
                                "assistant_message": "hello from live path",
                                "content_format": "text/plain",
                            }
                        ),
                    }
                }
            ],
            "usage": {
                "prompt_tokens": 10,
                "completion_tokens": 5,
                "total_tokens": 15,
            },
        }
        return httpx.Response(200, json=body)

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    gw = OpenAICompatibleModelGateway(settings=settings, http_client=client)
    resp = gw.complete(
        ModelRequest(
            role="profile_chat",
            prompt_ref=prompt_ref_for("profile_chat"),
            context={"untrusted_user": {"message": "hi"}},
            model_policy_ref="profile_chat_v0_live",
        )
    )
    assert resp.structured["assistant_message"] == "hello from live path"
    assert resp.usage is not None
    assert resp.usage.total_tokens == 15
    assert resp.raw_model_ref is not None
    assert "unit-model" in resp.raw_model_ref


def test_openai_compatible_deepseek_disables_thinking(
    monkeypatch: pytest.MonkeyPatch, clear_settings: None
) -> None:
    settings = Settings(
        app_env="local",
        model_gateway_mode="live",
        model_api_key="sk-test-not-a-real-key-for-unit",
        model_base_url="https://api.deepseek.com",
        model_name="deepseek-flash",
        model_max_retries=0,
    )
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content.decode())
        body = {
            "id": "chatcmpl_ds",
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {
                        "role": "assistant",
                        "content": json.dumps(
                            {
                                "assistant_message": "ok",
                                "content_format": "text/plain",
                            }
                        ),
                    },
                }
            ],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        }
        return httpx.Response(200, json=body)

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    gw = OpenAICompatibleModelGateway(settings=settings, http_client=client)
    gw.complete(
        ModelRequest(
            role="profile_chat",
            prompt_ref=prompt_ref_for("profile_chat"),
            context={"untrusted_user": {"message": "hi"}},
            model_policy_ref="profile_chat_v0_live",
        )
    )
    assert seen["body"].get("thinking") == {"type": "disabled"}
    assert seen["body"].get("response_format") == {"type": "json_object"}


def test_openai_compatible_retries_empty_content(
    monkeypatch: pytest.MonkeyPatch, clear_settings: None
) -> None:
    settings = Settings(
        app_env="local",
        model_gateway_mode="live",
        model_api_key="sk-test-not-a-real-key-for-unit",
        model_base_url="https://api.deepseek.com",
        model_name="deepseek-flash",
        model_max_retries=0,
    )
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            body = {
                "id": "chatcmpl_empty",
                "choices": [
                    {
                        "finish_reason": "length",
                        "message": {
                            "role": "assistant",
                            "content": "",
                            "reasoning_content": "thinking...",
                        },
                    }
                ],
                "usage": {
                    "prompt_tokens": 10,
                    "completion_tokens": 50,
                    "total_tokens": 60,
                },
            }
            return httpx.Response(200, json=body)
        body = {
            "id": "chatcmpl_ok",
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {
                        "role": "assistant",
                        "content": json.dumps(
                            {
                                "assistant_message": "recovered",
                                "content_format": "text/plain",
                            }
                        ),
                    },
                }
            ],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        }
        return httpx.Response(200, json=body)

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    gw = OpenAICompatibleModelGateway(settings=settings, http_client=client)
    resp = gw.complete(
        ModelRequest(
            role="profile_chat",
            prompt_ref=prompt_ref_for("profile_chat"),
            context={"untrusted_user": {"message": "hi"}},
            model_policy_ref="profile_chat_v0_live",
        )
    )
    assert calls["n"] == 2
    assert resp.structured["assistant_message"] == "recovered"


def test_parse_structured_extracts_json_object() -> None:
    data = OpenAICompatibleModelGateway._parse_structured(
        'Sure.\n```json\n{"assistant_message":"x","content_format":"text/plain"}\n```\n',
        role="profile_chat",
    )
    assert data == {"assistant_message": "x", "content_format": "text/plain"}


def test_wiring_profile_chat_request_uses_mode_policy(
    monkeypatch: pytest.MonkeyPatch, clear_settings: None
) -> None:
    monkeypatch.setenv("MODEL_GATEWAY_MODE", "fake")
    get_settings.cache_clear()
    req = build_profile_chat_request(
        user_message="hello",
        learner_summary={"role_label": "AI 开发者"},
    )
    assert req.role == "profile_chat"
    assert req.model_policy_ref == "profile_chat_v0_fake"
    assert req.prompt_ref.version == "0.3.0"


def test_teaching_policy_ref_live(
    monkeypatch: pytest.MonkeyPatch, clear_settings: None
) -> None:
    settings = Settings(app_env="local", model_gateway_mode="live")
    assert teaching_policy_ref("teaching_decision", settings) == (
        "teaching_decision_v0_live"
    )
    assert teaching_policy_ref("teaching_reply", settings) == "teaching_reply_v0_live"


def test_get_model_gateway_reset(
    monkeypatch: pytest.MonkeyPatch, clear_settings: None
) -> None:
    monkeypatch.setenv("MODEL_GATEWAY_MODE", "fake")
    get_settings.cache_clear()
    clear_model_gateway_cache()
    a = get_model_gateway()
    b = get_model_gateway()
    assert a is b
    fake = FakeModelGateway()
    reset_model_gateway_for_tests(fake)
    assert get_model_gateway() is fake


def test_profile_chat_http_live_missing_config_returns_503(
    monkeypatch: pytest.MonkeyPatch, clear_settings: None
) -> None:
    """DF-05 可记录路径：live 缺钥 → HTTP 503 MODEL_CONFIG_MISSING（非假绿 mock）。"""
    from fastapi.testclient import TestClient

    from app.adapters.langgraph.orchestrator import reset_graph_orchestrator_for_tests
    from app.core.auth import CSRF_HEADER
    from app.core.profiles import reset_profile_store_for_tests
    from app.core.rate_limit import reset_login_rate_limiter_for_tests
    from app.core.session import MemorySessionStore, reset_session_store_for_tests
    from app.core.users import reset_user_store_for_tests
    from app.main import create_app
    from tests.helpers.auth import login_as

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("SANDBOX_BACKEND", "e2b")
    monkeypatch.setenv("E2B_API_KEY", "test-startup-only")
    monkeypatch.setenv("MODEL_GATEWAY_MODE", "live")
    monkeypatch.setenv("MODEL_API_KEY", "")
    monkeypatch.setenv("MODEL_BASE_URL", "")
    monkeypatch.setenv("MODEL_NAME", "")
    monkeypatch.setenv("PERSISTENCE_STRICT", "false")
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    get_settings.cache_clear()
    clear_model_gateway_cache()
    reset_session_store_for_tests(MemorySessionStore())
    reset_user_store_for_tests()
    reset_profile_store_for_tests()
    reset_login_rate_limiter_for_tests()
    reset_graph_orchestrator_for_tests()

    app = create_app()
    with TestClient(app) as client:
        csrf = login_as(client, user_id="usr_df05_missing_key")
        role = client.put(
            "/api/v2/me/profile/role",
            headers={CSRF_HEADER: csrf},
            json={"preset": "backend_developer"},
        )
        assert role.status_code == 200
        chat = client.post(
            "/api/v2/me/profile/chat/turns",
            headers={CSRF_HEADER: csrf},
            json={"message": "I use Python daily."},
        )
        assert chat.status_code == 200
        from tests.helpers.sse import generation_events

        events = generation_events(chat)
        error = next(payload for name, payload in events if name == "error")
        assert error["code"] == "MODEL_CONFIG_MISSING"
        assert error["details"]["gateway_mode"] == "live"
        assert error["details"]["surface"] == "profile_chat"
        assert "MODEL_API_KEY" in error["details"]["missing_fields"]
        assert "done" not in [name for name, _payload in events]
        # Must not silently succeed with Fake/mock copy.
        assert "[mock]" not in (chat.text or "").lower()

    get_settings.cache_clear()
    clear_model_gateway_cache()
    reset_session_store_for_tests(MemorySessionStore())
    reset_user_store_for_tests()
    reset_profile_store_for_tests()
    reset_login_rate_limiter_for_tests()
    # Restore Fake orchestrator for subsequent tests in the same process.
    monkeypatch.setenv("MODEL_GATEWAY_MODE", "fake")
    get_settings.cache_clear()
    clear_model_gateway_cache()
    reset_graph_orchestrator_for_tests()
