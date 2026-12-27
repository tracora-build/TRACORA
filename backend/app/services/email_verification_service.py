from datetime import datetime, timedelta, timezone

from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from app.models.user import User
from app.models.email_verification import EmailVerification
from app.utils.security import SecurityUtils
from app.services.email_service import EmailService


class EmailVerificationService:

    TOKEN_EXPIRY_MINUTES = 15

    @staticmethod
    def create_verification(user):
        """
        Generate a single-use email verification token,
        store only its SHA-256 hash, and send the raw token by email.
        """

        if not user or not user.user_id:
            raise ValueError("Valid user is required.")

        if user.is_email_verified:
            raise ValueError("Email is already verified.")

        token = SecurityUtils.generate_secure_token()
        token_hash = SecurityUtils.generate_token_hash(token)

        expires_at = datetime.now(timezone.utc) + timedelta(
            minutes=EmailVerificationService.TOKEN_EXPIRY_MINUTES
        )

        verification = EmailVerification(
            user_id=user.user_id,
            token_hash=token_hash,
            expires_at=expires_at,
            is_used=False
        )

        try:
            # Invalidate previous unused verification tokens.
            previous_tokens = EmailVerification.query.filter_by(
                user_id=user.user_id,
                is_used=False
            ).all()

            for previous in previous_tokens:
                previous.is_used = True
                previous.used_at = datetime.now(timezone.utc)

            db.session.add(verification)
            db.session.commit()

        except SQLAlchemyError:
            db.session.rollback()
            raise

        # Send email after database commit.
        try:
            EmailService.send_verification_email(
                recipient=user.email,
                token=token
            )
        except Exception:
            # Invalidate the token if email delivery fails.
            verification.is_used = True
            verification.used_at = datetime.now(timezone.utc)
            db.session.commit()
            raise RuntimeError(
                "Verification email could not be sent. Please try again."
            )

        return True

    @staticmethod
    def verify_email(token):
        """
        Verify the token and activate email verification.
        A token can only be used once.
        """

        if not token or not isinstance(token, str):
            return False, "Verification token is required."

        token_hash = SecurityUtils.generate_token_hash(token)

        try:
            verification = EmailVerification.query.filter_by(
                token_hash=token_hash,
                is_used=False
            ).with_for_update().first()

            if not verification:
                return False, "Invalid or already used verification token."

            now = datetime.now(timezone.utc)
            expiry = verification.expires_at

            if expiry.tzinfo is None:
                expiry = expiry.replace(tzinfo=timezone.utc)

            if expiry <= now:
                verification.is_used = True
                verification.used_at = now
                db.session.commit()
                return False, "Verification token has expired."

            user = db.session.get(User, verification.user_id)

            if not user or not user.is_active:
                return False, "User account is unavailable."

            if user.is_email_verified:
                verification.is_used = True
                verification.used_at = now
                db.session.commit()
                return True, "Email is already verified."

            user.is_email_verified = True
            verification.is_used = True
            verification.used_at = now

            db.session.commit()

            return True, "Email verified successfully."

        except SQLAlchemyError:
            db.session.rollback()
            raise

    @staticmethod
    def resend_verification(user):
        """
        Resend verification email for an unverified account.
        """

        if not user:
            raise ValueError("User not found.")

        if user.is_email_verified:
            raise ValueError("Email is already verified.")

        return EmailVerificationService.create_verification(user)