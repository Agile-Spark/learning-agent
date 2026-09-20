"""Optional live send to the inbox named in the developer environment.

Pytest sets APP_ENV=test, so Settings does not load `.env`. This test reads
only mail keys from the process environment, then from the repo-root `.env`.
It skips unless SMTP_HOST, SMTP_FROM, and TEST_MAIL_TO are set. CI has none
of those, so the default suite does not open a network connection.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from app.core.config import Settings
from app.core.mailer import MailMessage, SmtpMailer

_MAIL_KEYS = (
    "SMTP_HOST",
    "SMTP_PORT",
    "SMTP_USERNAME",
    "SMTP_PASSWORD",
    "SMTP_FROM",
    "SMTP_STARTTLS",
    "SMTP_SSL",
    "TEST_MAIL_TO",
)
_REPO_ROOT = Path(__file__).resolve().parents[2]


def _mail_env() -> dict[str, str]:
    values: dict[str, str] = {}
    for key in _MAIL_KEYS:
        raw = os.environ.get(key, "").strip()
        if raw:
            values[key] = raw
    env_file = _REPO_ROOT / ".env"
    if not env_file.is_file():
        return values
    for line in env_file.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, raw_value = stripped.split("=", 1)
        key = key.strip()
        if key not in _MAIL_KEYS or key in values:
            continue
        value = raw_value.strip().strip('"').strip("'")
        if value:
            values[key] = value
    return values


def test_smtp_ssl_uses_implicit_tls(monkeypatch: pytest.MonkeyPatch) -> None:
    opened: dict[str, object] = {}

    class _FakeSsl:
        def __init__(self, host: str, port: int, timeout: float | None = None) -> None:
            opened["host"] = host
            opened["port"] = port
            opened["timeout"] = timeout

        def __enter__(self) -> _FakeSsl:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def starttls(self) -> None:
            raise AssertionError("implicit TLS must not call STARTTLS")

        def login(self, username: str, password: str) -> None:
            opened["login"] = username

        def send_message(self, message: object) -> None:
            opened["sent"] = True

    monkeypatch.setattr("app.core.mailer.smtplib.SMTP_SSL", _FakeSsl)
    settings = Settings(
        app_env="development",
        smtp_host="smtp.example.com",
        smtp_port=465,
        smtp_username="sender@example.com",
        smtp_password="secret",
        smtp_from="sender@example.com",
        smtp_starttls=False,
        smtp_ssl=True,
    )
    SmtpMailer(settings).send(
        MailMessage(to="inbox@example.com", subject="s", text="t")
    )
    assert opened == {
        "host": "smtp.example.com",
        "port": 465,
        "timeout": 20,
        "login": "sender@example.com",
        "sent": True,
    }


def test_smtp_sends_to_configured_inbox() -> None:
    cfg = _mail_env()
    host = cfg.get("SMTP_HOST", "")
    sender = cfg.get("SMTP_FROM", "")
    recipient = cfg.get("TEST_MAIL_TO", "")
    if not host or not sender or not recipient:
        pytest.skip("SMTP_HOST, SMTP_FROM, and TEST_MAIL_TO are not configured")

    starttls_raw = cfg.get("SMTP_STARTTLS", "true").lower()
    ssl_raw = cfg.get("SMTP_SSL", "false").lower()
    settings = Settings(
        app_env="development",
        mail_transport="smtp",
        smtp_host=host,
        smtp_port=int(cfg.get("SMTP_PORT", "587")),
        smtp_username=cfg.get("SMTP_USERNAME") or None,
        smtp_password=cfg.get("SMTP_PASSWORD") or None,
        smtp_from=sender,
        smtp_starttls=starttls_raw not in {"0", "false", "no"},
        smtp_ssl=ssl_raw in {"1", "true", "yes"},
    )
    SmtpMailer(settings).send(
        MailMessage(
            to=recipient,
            subject="LearningAgent mail test",
            text="This message confirms the configured inbox can receive mail.",
        )
    )
