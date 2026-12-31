"""Transactional email (memory | console | smtp backends)."""
from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

from flask import current_app

logger = logging.getLogger("tracora.email")


def send_email(to: str, subject: str, body: str) -> bool:
    backend = current_app.config["EMAIL_BACKEND"]
    if backend == "memory":
        current_app.extensions.setdefault("tracora_outbox", []).append({"to": to, "subject": subject, "body": body})
        return True
    if backend == "console":
        # Development convenience only: the body (with the one-time link) is printed locally.
        logger.warning("EMAIL (console backend) to=%s subject=%s\n%s", to, subject, body)
        return True
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = current_app.config["EMAIL_FROM"], to, subject
    message.set_content(body)
    cfg = current_app.config
    try:
        with smtplib.SMTP(cfg["SMTP_HOST"], cfg["SMTP_PORT"], timeout=15) as smtp:
            if cfg["SMTP_STARTTLS"]:
                smtp.starttls()
            if cfg["SMTP_USERNAME"]:
                smtp.login(cfg["SMTP_USERNAME"], cfg["SMTP_PASSWORD"])
            smtp.send_message(message)
        return True
    except (smtplib.SMTPException, OSError):
        logger.error("email_delivery_failed", extra={"subject": subject})
        return False


def send_verification_email(email: str, full_name: str, token: str) -> bool:
    link = f"{current_app.config['FRONTEND_URL']}/verify-email?token={token}"
    return send_email(email, "Verify your TRACORA account",
                      f"Hello {full_name},\n\nConfirm your email address within "
                      f"{current_app.config['EMAIL_VERIFY_TTL_HOURS']} hours:\n{link}\n\n"
                      "If you did not register, ignore this message.")


def send_password_reset_email(email: str, full_name: str, token: str) -> bool:
    link = f"{current_app.config['FRONTEND_URL']}/reset-password?token={token}"
    return send_email(email, "Reset your TRACORA password",
                      f"Hello {full_name},\n\nUse this link within "
                      f"{current_app.config['PASSWORD_RESET_TTL_MINUTES']} minutes to choose a new password:\n"
                      f"{link}\n\nIf you did not request this, you can ignore this message.")


def send_security_notice(email: str, full_name: str, text: str) -> bool:
    return send_email(email, "TRACORA security notice", f"Hello {full_name},\n\n{text}\n")
