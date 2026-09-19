"""E2B sandbox adapter (T6.1) — strong isolation via vendor API; fail-closed without key.

Uses httpx against the E2B platform API. Transport is injectable for unit tests
(recorded / stub). Never injects production secrets into the sandbox env.
stdout/stderr are truncated and always marked streams_untrusted by SandboxExecuteResult.
"""

from __future__ import annotations

import base64
import json
import logging
import re
import time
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

# envd listens on 49983. 49999 is the old code-interpreter port; the gateway
# answers 502 "sandbox not found" if file/process calls go there.
_ENVD_PORT = 49983
_SANDBOX_API = "https://sandbox.e2b.app"
_EXIT_STATUS = re.compile(r"(\d+)\s*$")
# Vendor create has no memory field. The `base` template is the one with a
# documented 512 MiB cap. Any other template, or root, must not be a pass.
_BASE_TEMPLATE_ID = "base"
_BASE_TEMPLATE_MEMORY_MB = 512
_RUN_USER = "user"


def limits_allow_pass(*, template_id: str, memory_mb: int, run_user: str) -> bool:
    """True only when a known memory cap and a non-root user are both set."""
    if template_id != _BASE_TEMPLATE_ID or memory_mb != _BASE_TEMPLATE_MEMORY_MB:
        return False
    if run_user != _RUN_USER or run_user in {"", "root", "0"}:
        return False
    return True


def _non_root_authorization(run_user: str) -> str:
    if not limits_allow_pass(
        template_id=_BASE_TEMPLATE_ID,
        memory_mb=_BASE_TEMPLATE_MEMORY_MB,
        run_user=run_user,
    ):
        msg = "Refusing sandbox process: run user is not the non-root user"
        raise RuntimeError(msg)
    token = base64.b64encode(f"{run_user}:".encode()).decode("ascii")
    return f"Basic {token}"


def _decode_stream_chunk(value: object) -> str:
    if not isinstance(value, str) or not value:
        return ""
    try:
        return base64.b64decode(value, validate=True).decode("utf-8", errors="replace")
    except (ValueError, UnicodeError):
        return value


def _consume_process_event(
    event: dict[str, Any],
    stdout: list[str],
    stderr: list[str],
) -> int | None:
    """Apply one StartResponse. Return an exit code when the process ends."""
    payload = event.get("event") if isinstance(event.get("event"), dict) else event
    if not isinstance(payload, dict):
        return None
    data = payload.get("data")
    if isinstance(data, dict):
        if "stdout" in data:
            stdout.append(_decode_stream_chunk(data.get("stdout")))
        if "stderr" in data:
            stderr.append(_decode_stream_chunk(data.get("stderr")))
    end = payload.get("end")
    if not isinstance(end, dict):
        return None
    status = str(end.get("status") or "")
    match = _EXIT_STATUS.search(status)
    if match is not None:
        return int(match.group(1))
    if end.get("exited") is True:
        return 0
    if end.get("error"):
        raise RuntimeError("E2B process ended with error")
    return 1


def _events_from_connect_frames(raw: bytes) -> list[dict[str, Any]] | None:
    """Decode Connect streaming envelopes. None if the body is not framed."""
    if not raw or raw[:1] in {b"{", b"["}:
        return None
    offset = 0
    events: list[dict[str, Any]] = []
    while offset < len(raw):
        if offset + 5 > len(raw):
            return None
        flags = raw[offset]
        length = int.from_bytes(raw[offset + 1 : offset + 5], "big")
        offset += 5
        if flags & 0x01 or length > len(raw) - offset:
            return None
        payload = raw[offset : offset + length]
        offset += length
        if flags & 0x02:
            trailer = json.loads(payload.decode("utf-8")) if payload else {}
            if isinstance(trailer, dict) and trailer.get("error"):
                raise RuntimeError("E2B process stream error")
            continue
        if not payload:
            continue
        event = json.loads(payload.decode("utf-8"))
        if isinstance(event, dict):
            events.append(event)
    return events or None


def _parse_process_stream(raw: bytes | str) -> tuple[int, str, str]:
    data = raw.encode("utf-8") if isinstance(raw, str) else raw
    framed = _events_from_connect_frames(data)
    events = framed
    if events is None:
        events = []
        for line in data.decode("utf-8", errors="replace").splitlines():
            stripped = line.strip()
            if not stripped.startswith("{"):
                continue
            try:
                event = json.loads(stripped)
            except json.JSONDecodeError:
                continue
            if isinstance(event, dict):
                events.append(event)
    stdout: list[str] = []
    stderr: list[str] = []
    exit_code: int | None = None
    for event in events:
        found = _consume_process_event(event, stdout, stderr)
        if found is not None:
            exit_code = found
    if exit_code is None:
        raise RuntimeError("E2B process stream missing end event")
    return exit_code, "".join(stdout), "".join(stderr)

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
        memory_mb: int,
        run_user: str,
    ) -> str:
        """Return vendor sandbox_id."""
        ...

    def run_python(
        self,
        *,
        sandbox_id: str,
        source_text: str,
        timeout_seconds: int,
        run_user: str,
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
        memory_mb: int,
        run_user: str,
    ) -> str:
        # Hard gate: caller must pass False; double-check here.
        if allow_internet_access:
            msg = "E2B create refused: allow_internet_access must be False (HG-1)"
            raise RuntimeError(msg)
        if not limits_allow_pass(
            template_id=template_id,
            memory_mb=memory_mb,
            run_user=run_user,
        ):
            msg = "E2B create refused: memory cap or non-root user missing"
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

    def _envd_headers(self, sandbox_id: str) -> dict[str, str]:
        headers = {
            "E2b-Sandbox-Id": sandbox_id,
            "E2b-Sandbox-Port": str(_ENVD_PORT),
        }
        token = self._envd_tokens.get(sandbox_id)
        if token:
            headers["X-Access-Token"] = token
        return headers

    def _post_when_ready(
        self,
        url: str,
        *,
        headers: dict[str, str],
        timeout: float,
        content: bytes | None = None,
        params: dict[str, str] | None = None,
    ) -> httpx.Response:
        """Retry 502 while the new sandbox is not yet routable."""
        last: httpx.Response | None = None
        for attempt in range(6):
            last = self._client.post(
                url,
                headers=headers,
                content=content,
                params=params,
                timeout=timeout,
            )
            if last.status_code != 502 or attempt == 5:
                return last
            time.sleep(0.4 * (attempt + 1))
        assert last is not None
        return last

    def run_python(
        self,
        *,
        sandbox_id: str,
        source_text: str,
        timeout_seconds: int,
        run_user: str,
    ) -> tuple[int, str, str]:
        auth = _non_root_authorization(run_user)
        write_headers = self._envd_headers(sandbox_id)
        write_headers["Content-Type"] = "application/octet-stream"
        write_headers["Authorization"] = auth
        write_resp = self._post_when_ready(
            f"{_SANDBOX_API}/files",
            headers=write_headers,
            params={"path": "/home/user/main.py"},
            content=source_text.encode("utf-8"),
            timeout=float(timeout_seconds + 5),
        )
        if write_resp.status_code >= 400:
            raise RuntimeError(f"E2B write failed status={write_resp.status_code}")

        if self._owns_client:
            return _run_python_with_sdk(
                api_key=self._api_key,
                sandbox_id=sandbox_id,
                timeout_seconds=timeout_seconds,
                run_user=run_user,
            )

        start_headers = self._envd_headers(sandbox_id)
        start_headers["Content-Type"] = "application/connect+json"
        start_headers["Connect-Protocol-Version"] = "1"
        start_headers["Connect-Timeout-Ms"] = str(timeout_seconds * 1000)
        start_headers["Authorization"] = auth
        start_resp = self._post_when_ready(
            f"{_SANDBOX_API}/process.Process/Start",
            headers=start_headers,
            content=json.dumps(
                {
                    "process": {
                        "cmd": "python3",
                        "args": ["/home/user/main.py"],
                    },
                    "stdin": False,
                }
            ).encode("utf-8"),
            timeout=float(timeout_seconds + 15),
        )
        if start_resp.status_code >= 400:
            raise RuntimeError(
                f"E2B process start failed status={start_resp.status_code}"
            )
        return _parse_process_stream(start_resp.content)

    def destroy_sandbox(self, sandbox_id: str) -> None:
        try:
            self._client.delete(
                f"{self._api_base}/sandboxes/{sandbox_id}",
                headers=self._headers(),
                timeout=15.0,
            )
        finally:
            self._envd_tokens.pop(sandbox_id, None)


def _run_python_with_sdk(
    *,
    api_key: str,
    sandbox_id: str,
    timeout_seconds: int,
    run_user: str,
) -> tuple[int, str, str]:
    """Run the uploaded file with the official client.

    The process stream is protobuf, not the JSON envelopes we can parse.
    A non-zero exit is a check result, not an environment failure.
    ``user`` is the envd non-root account; omitting it must not be a pass.
    """
    from e2b import Sandbox
    from e2b.sandbox.commands.command_handle import CommandExitException

    _non_root_authorization(run_user)
    sandbox = Sandbox.connect(
        sandbox_id,
        api_key=api_key,
        timeout=timeout_seconds,
    )
    try:
        result = sandbox.commands.run(
            "python3 /home/user/main.py",
            user=run_user,
            timeout=float(timeout_seconds),
        )
    except CommandExitException as exc:
        return int(exc.exit_code), exc.stdout or "", exc.stderr or ""
    return int(result.exit_code), result.stdout or "", result.stderr or ""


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
        memory_mb: int = _BASE_TEMPLATE_MEMORY_MB,
        run_user: str = _RUN_USER,
        transport: E2BTransport | None = None,
    ) -> None:
        self._timeout = timeout_seconds
        self._output_max = output_max_chars
        self._template_id = template_id
        self._memory_mb = memory_mb
        self._run_user = run_user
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
                    "isolated": True,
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
                meta={"adapter": "e2b", "isolated": True, "streams_untrusted": True},
            )

        sandbox_id: str | None = None
        limits_ok = limits_allow_pass(
            template_id=self._template_id,
            memory_mb=self._memory_mb,
            run_user=self._run_user,
        )
        if not limits_ok:
            return SandboxExecuteResult(
                status=SANDBOX_STATUS_UNKNOWN,
                stdout="",
                stderr="",
                quota_units=request.quota_units,
                detail="sandbox_resource_limit",
                meta={
                    "adapter": "e2b",
                    "isolated": True,
                    "streams_untrusted": True,
                    "memory_limit_mb": self._memory_mb,
                    "run_user": self._run_user,
                    "resource_limit_applied": False,
                },
            )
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
                memory_mb=self._memory_mb,
                run_user=self._run_user,
            )
            exit_code, stdout, stderr = self._transport.run_python(
                sandbox_id=sandbox_id,
                source_text=source,
                timeout_seconds=self._timeout,
                run_user=self._run_user,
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
                    "isolated": True,
                    "sandbox_id_suffix": sandbox_id[-8:] if sandbox_id else "",
                    "exit_code": exit_code,
                    "network_denied": True,
                    "streams_untrusted": True,
                    "destroyed": True,
                    "memory_limit_mb": self._memory_mb,
                    "run_user": self._run_user,
                    "resource_limit_applied": True,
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
                    "isolated": True,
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
                    "isolated": True,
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
