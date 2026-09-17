"""E2B sandbox adapter (T6.1) — strong isolation via vendor API; fail-closed without key.

Uses httpx against the E2B platform API. Transport is injectable for unit tests
(recorded / stub). Never injects production secrets into the sandbox env.
stdout/stderr are truncated and always marked streams_untrusted by SandboxExecuteResult.
"""

from __future__ import annotations

import logging
from typing import Any, Protocol

import httpx

from app.adapters.sandbox.language import is_allowed_language, language_rejection_detail
from app.ports.sandbox import (
    SANDBOX_STATUS_FAILED,
    SANDBOX_STATUS_SUCCEEDED,
    SANDBOX_STATUS_TIMEOUT,
    SANDBOX_STATUS_UNKNOWN,
    SandboxExecuteRequest,
    SandboxExecuteResult,
    SandboxTestCaseResult,
)

logger = logging.getLogger(__name__)

# Forbidden env key prefixes / names — never forward into sandbox create envVars.
_FORBIDDEN_ENV_PREFIXES = (
    "DATABASE",
    "POSTGRES",
    "REDIS",
    "OPENAI",
    "ANTHROPIC",
    "AWS_",
    "AZURE_",
    "GCP_",
    "GOOGLE_",
    "OIDC_",
    "LA_",
    "MODEL_",
    "SESSION_",
    "CSRF_",
    "SECRET",
    "PASSWORD",
    "TOKEN",
    "API_KEY",
    "PRIVATE",
)


class E2BTransport(Protocol):
    """Minimal vendor surface for create → execute → destroy."""

    def create_sandbox(
        self,
        *,
        template_id: str,
        timeout_seconds: int,
        allow_internet_access: bool,
        metadata: dict[str, str],
        env_vars: dict[str, str],
    ) -> str:
        """Return vendor sandbox_id."""
        ...

    def run_python(
        self,
        *,
        sandbox_id: str,
        source_text: str,
        timeout_seconds: int,
    ) -> tuple[int, str, str]:
        """Return (exit_code, stdout, stderr)."""
        ...

    def destroy_sandbox(self, sandbox_id: str) -> None: ...


class HttpxE2BTransport:
    """E2B platform + envd process API via httpx (no official SDK required)."""

    def __init__(
        self,
        *,
        api_key: str,
        api_base_url: str = "https://api.e2b.app",
        client: httpx.Client | None = None,
    ) -> None:
        self._api_key = api_key
        self._api_base = api_base_url.rstrip("/")
        self._client = client or httpx.Client(timeout=60.0)
        self._owns_client = client is None
        self._envd_tokens: dict[str, str] = {}

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def _headers(self) -> dict[str, str]:
        return {"X-API-Key": self._api_key, "Content-Type": "application/json"}

    def create_sandbox(
        self,
        *,
        template_id: str,
        timeout_seconds: int,
        allow_internet_access: bool,
        metadata: dict[str, str],
        env_vars: dict[str, str],
    ) -> str:
        # Hard gate: caller must pass False; double-check here.
        if allow_internet_access:
            msg = "E2B create refused: allow_internet_access must be False (HG-1)"
            raise RuntimeError(msg)
        body: dict[str, Any] = {
            "templateID": template_id,
            "timeout": timeout_seconds,
            "allow_internet_access": False,
            "network": {"denyOut": ["0.0.0.0/0"]},
            "metadata": metadata,
            "envVars": env_vars,
            "secure": True,
        }
        resp = self._client.post(
            f"{self._api_base}/sandboxes",
            headers=self._headers(),
            json=body,
        )
        if resp.status_code >= 400:
            raise RuntimeError(
                f"E2B create failed status={resp.status_code} body={resp.text[:200]}"
            )
        data = resp.json()
        sandbox_id = str(data.get("sandboxID") or data.get("sandboxId") or "")
        if not sandbox_id:
            raise RuntimeError("E2B create response missing sandboxID")
        token = data.get("envdAccessToken")
        if isinstance(token, str) and token:
            self._envd_tokens[sandbox_id] = token
        return sandbox_id

    def run_python(
        self,
        *,
        sandbox_id: str,
        source_text: str,
        timeout_seconds: int,
    ) -> tuple[int, str, str]:
        # Write source then exec via envd process API (shared host convention).
        host = f"https://49999-{sandbox_id}.e2b.app"
        headers = {"Content-Type": "application/json"}
        token = self._envd_tokens.get(sandbox_id)
        if token:
            headers["X-Access-Token"] = token
        # Write file
        write_resp = self._client.post(
            f"{host}/files",
            headers=headers,
            params={"path": "/home/user/main.py"},
            content=source_text.encode("utf-8"),
            timeout=timeout_seconds + 5,
        )
        if write_resp.status_code >= 400:
            raise RuntimeError(
                f"E2B write failed status={write_resp.status_code}"
            )
        # Start process
        start_resp = self._client.post(
            f"{host}/processes",
            headers=headers,
            json={
                "cmd": "python3",
                "args": ["/home/user/main.py"],
                "timeout": timeout_seconds * 1000,
            },
            timeout=timeout_seconds + 10,
        )
        if start_resp.status_code >= 400:
            raise RuntimeError(
                f"E2B process start failed status={start_resp.status_code}"
            )
        result = start_resp.json()
        exit_code = int(result.get("exitCode") or result.get("exit_code") or 0)
        stdout = str(result.get("stdout") or "")
        stderr = str(result.get("stderr") or "")
        return exit_code, stdout, stderr

    def destroy_sandbox(self, sandbox_id: str) -> None:
        try:
            self._client.delete(
                f"{self._api_base}/sandboxes/{sandbox_id}",
                headers=self._headers(),
                timeout=15.0,
            )
        finally:
            self._envd_tokens.pop(sandbox_id, None)


def _assert_env_vars_safe(env_vars: dict[str, str]) -> None:
    for key in env_vars:
        upper = key.upper()
        for prefix in _FORBIDDEN_ENV_PREFIXES:
            if upper == prefix or upper.startswith(prefix) or prefix in upper:
                msg = f"Refusing to inject forbidden env into sandbox: {key}"
                raise RuntimeError(msg)


class E2BSandboxAdapter:
    """Real-vendor path. Requires API key or injected transport (tests)."""

    def __init__(
        self,
        *,
        api_key: str,
        api_base_url: str = "https://api.e2b.app",
        template_id: str = "base",
        timeout_seconds: int = 30,
        output_max_chars: int = 2000,
        transport: E2BTransport | None = None,
    ) -> None:
        self._timeout = timeout_seconds
        self._output_max = output_max_chars
        self._template_id = template_id
        if transport is not None:
            self._transport: E2BTransport = transport
        else:
            if not api_key.strip():
                msg = "E2B_API_KEY is required for E2BSandboxAdapter"
                raise ValueError(msg)
            self._transport = HttpxE2BTransport(
                api_key=api_key.strip(),
                api_base_url=api_base_url,
            )

    def execute(self, request: SandboxExecuteRequest) -> SandboxExecuteResult:
        if not is_allowed_language(request.language):
            return SandboxExecuteResult(
                status=SANDBOX_STATUS_FAILED,
                test_results=(
                    SandboxTestCaseResult(
                        test_id="language_whitelist",
                        passed=False,
                        message="language not allowed",
                    ),
                ),
                stdout="",
                stderr="",
                quota_units=request.quota_units,
                detail="LANGUAGE_NOT_ALLOWED",
                meta={
                    "adapter": "e2b",
                    "streams_untrusted": True,
                    **language_rejection_detail(request.language),
                },
            )

        # Fixture / rule_eval shortcuts are mock-dogfood only — e2b ignores them
        # for real execution; still allow empty source → failed.
        source = request.source_text or ""
        if not source.strip():
            return SandboxExecuteResult(
                status=SANDBOX_STATUS_FAILED,
                test_results=(
                    SandboxTestCaseResult(
                        test_id="empty_source",
                        passed=False,
                        message="empty source",
                    ),
                ),
                quota_units=request.quota_units,
                detail="empty_source",
                meta={"adapter": "e2b", "streams_untrusted": True},
            )

        sandbox_id: str | None = None
        try:
            env_vars: dict[str, str] = {}
            _assert_env_vars_safe(env_vars)
            sandbox_id = self._transport.create_sandbox(
                template_id=self._template_id,
                timeout_seconds=self._timeout,
                allow_internet_access=False,
                metadata={
                    "run_id": request.run_id,
                    "practice_id": request.practice_id,
                    # Never put source or secrets in metadata.
                    "execution_token_hint": (request.source_checksum or "")[:16],
                },
                env_vars=env_vars,
            )
            exit_code, stdout, stderr = self._transport.run_python(
                sandbox_id=sandbox_id,
                source_text=source,
                timeout_seconds=self._timeout,
            )
            stdout_t = stdout[: self._output_max]
            stderr_t = stderr[: self._output_max]
            if exit_code == 0:
                status = SANDBOX_STATUS_SUCCEEDED
                tests = (
                    SandboxTestCaseResult(test_id="e2b_exit_0", passed=True),
                )
            else:
                status = SANDBOX_STATUS_FAILED
                tests = (
                    SandboxTestCaseResult(
                        test_id="e2b_exit_nonzero",
                        passed=False,
                        message=f"exit_code={exit_code}",
                    ),
                )
            return SandboxExecuteResult(
                status=status,
                test_results=tests,
                stdout=stdout_t,
                stderr=stderr_t,
                quota_units=request.quota_units,
                detail=None,
                meta={
                    "adapter": "e2b",
                    "sandbox_id_suffix": sandbox_id[-8:] if sandbox_id else "",
                    "exit_code": exit_code,
                    "network_denied": True,
                    "streams_untrusted": True,
                    "destroyed": True,
                },
            )
        except TimeoutError:
            return SandboxExecuteResult(
                status=SANDBOX_STATUS_TIMEOUT,
                stdout="",
                stderr="",
                quota_units=request.quota_units,
                detail="sandbox_timeout",
                meta={
                    "adapter": "e2b",
                    "streams_untrusted": True,
                    "network_denied": True,
                },
            )
        except Exception as exc:  # noqa: BLE001 — map unknown vendor errors
            logger.warning(
                "e2b_execute_failed run_id=%s err_type=%s",
                request.run_id,
                type(exc).__name__,
            )
            return SandboxExecuteResult(
                status=SANDBOX_STATUS_UNKNOWN,
                stdout="",
                stderr="",
                quota_units=request.quota_units,
                detail="sandbox_vendor_error",
                meta={
                    "adapter": "e2b",
                    "streams_untrusted": True,
                    "error_type": type(exc).__name__,
                },
            )
        finally:
            if sandbox_id is not None:
                try:
                    self._transport.destroy_sandbox(sandbox_id)
                except Exception:  # noqa: BLE001
                    logger.warning(
                        "e2b_destroy_failed sandbox_suffix=%s",
                        sandbox_id[-8:],
                    )
