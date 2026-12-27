from datetime import datetime, timezone

import pyotp
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from app.models.mfa_credential import MFACredential
from app.utils.mfa_encryption import MFAEncryption


class MFAService:

    ISSUER_NAME = "TRACEBACK"

    @staticmethod
    def setup_mfa(user):
        """Generate a TOTP secret and save it in encrypted form."""

        if not user or not user.user_id or not user.is_active:
            raise ValueError("Valid active user is required.")

        try:
            credential = MFACredential.query.filter_by(
                user_id=user.user_id
            ).with_for_update().first()

            if credential and credential.is_enabled:
                raise ValueError("MFA is already enabled.")

            secret = pyotp.random_base32()
            encrypted_secret = MFAEncryption.encrypt_secret(secret)

            if credential:
                credential.secret_encrypted = encrypted_secret
                credential.failed_attempts = 0
                credential.locked_until = None
            else:
                credential = MFACredential(
                    user_id=user.user_id,
                    secret_encrypted=encrypted_secret,
                    is_enabled=False,
                    failed_attempts=0
                )
                db.session.add(credential)

            db.session.commit()

            provisioning_uri = pyotp.TOTP(secret).provisioning_uri(
                name=user.email,
                issuer_name=MFAService.ISSUER_NAME
            )

            return {
                "secret": secret,
                "provisioning_uri": provisioning_uri,
                "message": "Scan the QR code or enter the secret in your authenticator app."
            }

        except SQLAlchemyError:
            db.session.rollback()
            raise

        except Exception:
            db.session.rollback()
            raise

    @staticmethod
    def confirm_mfa_setup(user, otp):
        """Enable MFA only after a valid authenticator code is supplied."""

        if not user or not user.user_id:
            raise ValueError("Valid user is required.")

        if not isinstance(otp, str) or not otp.isdigit() or len(otp) != 6:
            return False, "A valid 6-digit OTP is required."

        try:
            credential = MFACredential.query.filter_by(
                user_id=user.user_id
            ).with_for_update().first()

            if not credential:
                return False, "MFA setup has not been started."

            if credential.is_enabled:
                return False, "MFA is already enabled."

            secret = MFAEncryption.decrypt_secret(
                credential.secret_encrypted
            )

            if not pyotp.TOTP(secret).verify(otp, valid_window=1):
                return False, "Invalid OTP. Please try again."

            now = datetime.now(timezone.utc)

            credential.is_enabled = True
            credential.enabled_at = now
            credential.last_verified_at = now
            credential.failed_attempts = 0
            credential.locked_until = None

            db.session.commit()

            return True, "MFA enabled successfully."

        except SQLAlchemyError:
            db.session.rollback()
            raise

        except Exception:
            db.session.rollback()
            raise

    @staticmethod
    def verify_mfa(user_id, otp):
        """Verify an OTP for an already enrolled user."""

        if not isinstance(otp, str) or not otp.isdigit() or len(otp) != 6:
            return False, "A valid 6-digit OTP is required."

        try:
            credential = MFACredential.query.filter_by(
                user_id=user_id,
                is_enabled=True
            ).with_for_update().first()

            if not credential:
                return False, "MFA is not enabled for this account."

            now = datetime.now(timezone.utc)
            locked_until = credential.locked_until

            if locked_until:
                if locked_until.tzinfo is None:
                    locked_until = locked_until.replace(
                        tzinfo=timezone.utc
                    )

                if locked_until > now:
                    return False, "MFA temporarily locked. Try again later."

            secret = MFAEncryption.decrypt_secret(
                credential.secret_encrypted
            )

            is_valid = pyotp.TOTP(secret).verify(
                otp,
                valid_window=1
            )

            if not is_valid:
                credential.failed_attempts += 1

                if credential.failed_attempts >= 5:
                    from datetime import timedelta

                    credential.locked_until = now + timedelta(minutes=5)
                    credential.failed_attempts = 0

                db.session.commit()

                return False, "Invalid MFA code."

            credential.failed_attempts = 0
            credential.locked_until = None
            credential.last_verified_at = now

            db.session.commit()

            return True, "MFA verification successful."

        except SQLAlchemyError:
            db.session.rollback()
            raise

        except Exception:
            db.session.rollback()
            raise