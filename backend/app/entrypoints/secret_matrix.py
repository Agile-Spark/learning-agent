"""L1 secret injection matrix (OPS-C2 / K-02) — process-scoped startup gates."""

from __future__ import annotations

import os

from app.core.config import Settings, is_placeholder_secret

# Env / Settings field names used in error messages (no secret values).
_MODEL_KEY_NAMES = ("MODEL_API_KEY",)
_SANDBOX_KEY_NAMES = ("E2B_API_KEY",)


class SecretMatrixViolation(RuntimeError):
    """Raised when a process holds vendor secrets forbidden for its SERVICE_NAME."""


def _has_real_secret(value: str | None) -> bool:
    if value is None:
        return False
    stripped = value.strip()
    if not stripped:
        return False
    return not is_placeholder_secret(stripped)


def assert_process_secret_matrix(settings: Settings, *, force: bool = False) -> None:
    """Fail closed when SERVICE_NAME contradicts L1 vendor-key placement.

    - ``api``: must not hold model or sandbox vendor secrets.
    - ``agent_worker``: must not hold sandbox vendor secrets.
    - ``sandbox_worker``: must not hold model vendor secrets.

    Skipped when ``APP_ENV=test``, process env ``LA_SKIP_SECRET_MATRIX=1``,
    or Settings ``la_skip_secret_matrix`` (from ``.env``). Pytest fixtures
    often use ``APP_ENV=development`` while a developer ``.env`` still holds
    Compose keys. Pass ``force=True`` to exercise the gate in unit tests.
    Compose / non-test process starts remain gated.
    """
    if not force:
        if settings.app_env == "test":
            return
        if os.environ.get("LA_SKIP_SECRET_MATRIX", "").strip() == "1":
            return
        if settings.la_skip_secret_matrix:
            return

    service = (settings.service_name or "").strip().lower()
    has_model = _has_real_secret(settings.model_api_key)
    has_sandbox = _has_real_secret(settings.e2b_api_key)

    if service == "api":
        forbidden: list[str] = []
        if has_model:
            forbidden.extend(_MODEL_KEY_NAMES)
        if has_sandbox:
            forbidden.extend(_SANDBOX_KEY_NAMES)
        if forbidden:
            keys = ", ".join(forbidden)
            msg = (
                f"L1 secret matrix (K-02): SERVICE_NAME=api must not hold "
                f"vendor secrets ({keys}). Unset them for the API process; "
                f"inject MODEL_* only into agent_worker and E2B_* only into "
                f"sandbox_worker. See docs/initiatives/RELEASE-1.0/specs/"
            )
            raise SecretMatrixViolation(msg)

    if service == "agent_worker" and has_sandbox:
        msg = (
            "L1 secret matrix (K-02): SERVICE_NAME=agent_worker must not hold "
            "sandbox vendor secrets (E2B_API_KEY). Inject E2B_* only into "
            "sandbox_worker."
        )
        raise SecretMatrixViolation(msg)

    if service == "sandbox_worker" and has_model:
        msg = (
            "L1 secret matrix (K-02): SERVICE_NAME=sandbox_worker must not hold "
            "model vendor secrets (MODEL_API_KEY). Inject MODEL_* only into "
            "agent_worker."
        )
        raise SecretMatrixViolation(msg)
