"""Minimal SMTP delivery for security-sensitive account emails."""
import logging
import smtplib
import ssl
from email.message import EmailMessage

from app.core.config import settings

logger = logging.getLogger(__name__)


def send_password_reset_email(recipient: str, reset_url: str) -> None:
    if not settings.smtp_host or not settings.smtp_from:
        raise RuntimeError("SMTP password recovery delivery is not configured")

    message = EmailMessage()
    message["Subject"] = f"{settings.app_name} password reset"
    message["From"] = settings.smtp_from
    message["To"] = recipient
    message.set_content(
        "A password reset was requested for your account.\n\n"
        f"Use this one-time link within {settings.password_reset_minutes} minutes:\n"
        f"{reset_url}\n\n"
        "If you did not request this change, you can ignore this email. "
        "Your password will not change unless the link is used."
    )

    context = ssl.create_default_context()
    if settings.smtp_use_ssl:
        with smtplib.SMTP_SSL(
            settings.smtp_host, settings.smtp_port, timeout=10, context=context
        ) as server:
            if settings.smtp_username:
                server.login(settings.smtp_username, settings.smtp_password)
            server.send_message(message)
    else:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
            server.ehlo()
            server.starttls(context=context)
            server.ehlo()
            if settings.smtp_username:
                server.login(settings.smtp_username, settings.smtp_password)
            server.send_message(message)
