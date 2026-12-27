import smtplib
import ssl

from email.message import EmailMessage
from flask import current_app


class EmailService:

    @staticmethod
    def send_email(recipient, subject, body):
        """Send an email using configured SMTP settings."""

        mail_server = current_app.config.get("MAIL_SERVER")
        mail_port = current_app.config.get("MAIL_PORT", 587)
        username = current_app.config.get("MAIL_USERNAME")
        password = current_app.config.get("MAIL_PASSWORD")
        sender = current_app.config.get("MAIL_DEFAULT_SENDER")

        if not all([mail_server, username, password, sender]):
            raise RuntimeError("Email configuration is incomplete.")

        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = sender
        message["To"] = recipient
        message.set_content(body)

        context = ssl.create_default_context()

        with smtplib.SMTP(mail_server, mail_port, timeout=15) as server:
            server.ehlo()
            server.starttls(context=context)
            server.ehlo()
            server.login(username, password)
            server.send_message(message)

        return True

    @staticmethod
    def send_verification_email(recipient, token):
        """Send account verification email."""

        frontend_url = current_app.config.get(
            "FRONTEND_URL",
            "http://localhost:5173"
        )

        verification_link = (
            f"{frontend_url}/verify-email?token={token}"
        )

        body = f"""
Hello,

Thank you for registering with TRACEBACK.

Please verify your email address using the link below:

{verification_link}

This verification link is valid for 15 minutes.

If you did not create this account, ignore this email.

TRACEBACK Security Team
"""

        return EmailService.send_email(
            recipient=recipient,
            subject="TRACEBACK - Verify Your Email",
            body=body
        )

    @staticmethod
    def send_password_reset_email(recipient, token):
        """Send password reset email."""

        frontend_url = current_app.config.get(
            "FRONTEND_URL",
            "http://localhost:5173"
        )

        reset_link = (
            f"{frontend_url}/reset-password?token={token}"
        )

        body = f"""
Hello,

A password reset was requested for your TRACEBACK account.

Use the link below to reset your password:

{reset_link}

This link expires in 15 minutes and can only be used once.

If you did not request this change, ignore this email.
Your existing password will remain unchanged.

TRACEBACK Security Team
"""

        return EmailService.send_email(
            recipient=recipient,
            subject="TRACEBACK - Password Reset",
            body=body
        )