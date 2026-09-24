"""Resolve SandboxPort from settings — never silently fall back to weak isolation."""

from __future__ import annotations

from typing import Literal

from app.adapters.sandbox.e2b_sandbox import E2BSandboxAdapter, E2BTransport
from app.adapters.sandbox.mock_sandbox import get_mock_sandbox
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.ports.sandbox import SandboxPort

SandboxBackend = Literal["mock", "e2b"]

# Permanently rejected backends (镇岳: 弱隔离自建生产否决).
_REJECTED_BACKENDS = frozenset(
    {
        "docker",
        "local_docker",
        "sidecar",
        "gvisor",
        "kata",
        "weak",
        "self_hosted_docker",
    }
)


def normalize_sandbox_backend(raw: str) -> str:
    return raw.strip().lower().replace("-", "_")


def resolve_sandbox_backend(settings: Settings | None = None) -> str:
    cfg = settings or get_settings()
    # Prefer SANDBOX_BACKEND; fall back to legacy SANDBOX_PROVIDER alias.
    raw = cfg.sandbox_backend or cfg.sandbox_provider or "e2b"
    return normalize_sandbox_backend(raw)


def assert_backend_allowed(backend: str) -> None:
    if backend in _REJECTED_BACKENDS:
        raise AppError(
            code="SANDBOX_UNAVAILABLE",
            message=(
                "Weak-isolation sandbox backends are rejected. "
                "A strong-isolation executor is required."
            ),
            status_code=503,
            details={"sandbox_backend": backend, "rejected": True},
        )
    if backend not in {"mock", "e2b"}:
        raise AppError(
            code="SANDBOX_UNAVAILABLE",
            message=f"Unknown sandbox backend: {backend}",
            status_code=503,
            details={"sandbox_backend": backend, "allowed": ["mock", "e2b"]},
        )


def assert_local_sandbox_startup(settings: Settings | None = None) -> None:
    """Validate sandbox credentials for a process that owns sandbox execution.

    The API deliberately does not receive ``E2B_API_KEY`` because of the L1
    secret matrix. It may start without that key and fail closed with
    ``SANDBOX_UNAVAILABLE`` when a sandbox operation is requested. The check
    remains strict for the sandbox worker, which is the process that calls E2B.
    """
    cfg = settings or get_settings()
    if cfg.app_env not in {"local", "development", "dev"}:
        return
    if (cfg.service_name or "").strip().lower() in {"api", "agent_worker"}:
        return
    backend = normalize_sandbox_backend(cfg.effective_sandbox_backend)
    key = (cfg.e2b_api_key or "").strip()
    if backend != "e2b" or not key:
        raise RuntimeError(
            "SANDBOX_UNAVAILABLE: local startup requires E2B_API_KEY "
            "and SANDBOX_BACKEND=e2b"
        )


def build_sandbox_adapter(
    settings: Settings | None = None,
    *,
    e2b_transport: E2BTransport | None = None,
) -> SandboxPort:
    """Construct the configured adapter. E2B without key → fail-closed (no mock downgrade)."""
    cfg = settings or get_settings()
    backend = resolve_sandbox_backend(cfg)
    assert_backend_allowed(backend)
    if backend == "mock":
        return get_mock_sandbox()
    # e2b
    key = (cfg.e2b_api_key or "").strip()
    if not key and e2b_transport is None:
        raise AppError(
            code="SANDBOX_UNAVAILABLE",
            message=(
                "Strong-isolation sandbox is not configured; refusing to run"
            ),
            status_code=503,
            details={"sandbox_backend": "e2b", "missing": "E2B_API_KEY"},
        )
    return E2BSandboxAdapter(
        api_key=key or "test-injected",
        api_base_url=cfg.e2b_api_base_url,
        template_id=cfg.e2b_template_id,
        timeout_seconds=cfg.sandbox_timeout_seconds,
        output_max_chars=cfg.sandbox_output_max_chars,
        memory_mb=cfg.sandbox_memory_limit_mb or 512,
        transport=e2b_transport,
    )


_sandbox: SandboxPort | None = None


def get_sandbox_adapter() -> SandboxPort:
    global _sandbox
    if _sandbox is None:
        _sandbox = build_sandbox_adapter()
    return _sandbox


def reset_sandbox_adapter_for_tests(adapter: SandboxPort | None = None) -> SandboxPort:
    global _sandbox
    _sandbox = adapter if adapter is not None else build_sandbox_adapter()
    return _sandbox


def clear_sandbox_adapter_cache() -> None:
    global _sandbox
    _sandbox = None
