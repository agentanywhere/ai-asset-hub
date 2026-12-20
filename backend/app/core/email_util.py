"""Optional SMTP delivery for operational emails (password reset, etc.)."""
from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage
from typing import Literal

from app.core.config import settings

log = logging.getLogger(__name__)

EmailSendOutcome = Literal["skipped_no_smtp", "sent", "failed"]


def smtp_is_configured() -> bool:
    """True when SMTP_HOST is set (operator hint only; does not guarantee delivery)."""
    return bool((settings.smtp_host or "").strip())


def send_plain_email(to_email: str, subject: str, body: str) -> EmailSendOutcome:
    """Send a plain-text email. Returns outcome for server-side logging (not exposed to clients)."""
    host = (settings.smtp_host or "").strip()
    if not host:
        log.warning("SMTP not configured (SMTP_HOST empty); email to %s was not sent", to_email)
        return "skipped_no_smtp"
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.email_from or settings.smtp_user or "noreply@localhost"
    msg["To"] = to_email
    msg.set_content(body)

    port = settings.smtp_port
    user = settings.smtp_user
    password = settings.smtp_password

    try:
        if settings.smtp_use_ssl:
            with smtplib.SMTP_SSL(host, port, timeout=45) as smtp:
                if user and password:
                    smtp.login(user, password)
                smtp.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=45) as smtp:
                if settings.smtp_starttls:
                    smtp.starttls()
                if user and password:
                    smtp.login(user, password)
                smtp.send_message(msg)
    except OSError as e:
        log.warning("SMTP send failed (network/socket): %s", e)
        return "failed"
    except smtplib.SMTPException as e:
        log.warning("SMTP send failed: %s", e)
        return "failed"

    return "sent"
