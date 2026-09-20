"""Outbound mail. CI captures messages; local SMTP delivers to a real inbox."""

from __future__ import annotations

import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Protocol

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.logging import get_logger

logger = get_logger("learningagent.mail")


@dataclass(frozen=True, slots=True)
class MailMessage:
    to: str
    subject: str
    text: str


class Mailer(Protocol):
    def send(self, message: MailMessage) -> None: ...


class CaptureMailer:
    """Test double. Not a product inbox."""

    def __init__(self) -> None:
        self.sent: list[MailMessage] = []

    def send(self, message: MailMessage) -> None:
        self.sent.append(message)

    def clear(self) -> None:
        self.sent.clear()


def _send_authenticated(
    client: smtplib.SMTP,
    settings: Settings,
    email: EmailMessage,
) -> None:
    username = (settings.smtp_username or "").strip()
    password = settings.smtp_password or ""
    if username:
        client.login(username, password)
    client.send_message(email)


class SmtpMailer:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def send(self, message: MailMessage) -> None:
        settings = self._settings
        host = (settings.smtp_host or "").strip()
        sender = (settings.smtp_from or "").strip()
        if not host or not sender:
            raise _mail_unavailable()
        email = EmailMessage()
        email["From"] = sender
        email["To"] = message.to
        email["Subject"] = message.subject
        email.set_content(message.text)
        try:
            if settings.smtp_ssl:
                with smtplib.SMTP_SSL(host, settings.smtp_port, timeout=20) as client:
                    _send_authenticated(client, settings, email)
            else:
                with smtplib.SMTP(host, settings.smtp_port, timeout=20) as client:
                    if settings.smtp_starttls:
                        client.starttls()
                    _send_authenticated(client, settings, email)
        except AppError:
            raise
        except Exception as exc:
            logger.warning(
                "mail_send_failed",
                extra={"event": "mail_send_failed", "err_type": type(exc).__name__},
            )
            raise AppError(
                code="MAIL_UNAVAILABLE",
                message="Email could not be sent",
                status_code=503,
            ) from exc
        logger.info("mail_sent", extra={"event": "mail_sent"})


_capture = CaptureMailer()


def get_capture_mailer() -> CaptureMailer:
    return _capture


def reset_capture_mailer_for_tests() -> CaptureMailer:
    _capture.clear()
    return _capture


def get_mailer(settings: Settings | None = None) -> Mailer:
    cfg = settings or get_settings()
    if cfg.app_env == "test" or (cfg.mail_transport or "").lower() == "capture":
        return _capture
    if not (cfg.smtp_host or "").strip() or not (cfg.smtp_from or "").strip():
        raise _mail_unavailable()
    return SmtpMailer(cfg)


def _mail_unavailable() -> AppError:
    return AppError(
        code="MAIL_UNAVAILABLE",
        message="Email delivery is not configured",
        status_code=503,
    )
