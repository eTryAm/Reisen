"""
Optional SMTP email delivery helper for Reisen notifications and provider activation invites.

Uses Python standard library `smtplib` when SMTP_HOST and SMTP_FROM_EMAIL/SMTP_USER are configured.
Never logs raw secret tokens in production and never requires paid external services.
"""

import asyncio
from dataclasses import dataclass
from email.message import EmailMessage
import smtplib
import structlog

from app.core.config import get_settings

logger = structlog.get_logger()


@dataclass(frozen=True)
class EmailDispatchResult:
    delivered: bool
    channel: str
    detail: str


def _send_smtp_sync(to_email: str, subject: str, body_text: str) -> None:
    settings = get_settings()
    msg = EmailMessage()
    sender = (settings.SMTP_FROM_EMAIL or settings.SMTP_USER or "noreply@reisen.in").strip()
    msg["From"] = sender
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body_text)

    with smtplib.SMTP(settings.SMTP_HOST.strip(), int(settings.SMTP_PORT), timeout=15) as server:
        if settings.SMTP_USE_TLS:
            server.starttls()
        if settings.SMTP_USER and settings.SMTP_PASSWORD:
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        server.send_message(msg)


async def send_email_notification(
    to_email: str,
    subject: str,
    body_text: str,
) -> EmailDispatchResult:
    settings = get_settings()
    if not to_email or "@" not in to_email:
        return EmailDispatchResult(delivered=False, channel="email", detail="Missing valid recipient email")

    if not settings.SMTP_HOST.strip() or not (settings.SMTP_FROM_EMAIL.strip() or settings.SMTP_USER.strip()):
        logger.info("SMTP not configured; skipping external email dispatch", subject=subject)
        return EmailDispatchResult(delivered=False, channel="email", detail="smtp_not_configured")

    try:
        await asyncio.to_thread(_send_smtp_sync, to_email.strip(), subject, body_text)
        return EmailDispatchResult(delivered=True, channel="email", detail="sent")
    except Exception as exc:
        logger.warning("SMTP email delivery failed", subject=subject, error=str(exc))
        return EmailDispatchResult(delivered=False, channel="email", detail="smtp_error")
