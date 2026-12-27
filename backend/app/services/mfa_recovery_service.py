import secrets
import string
import hashlib
import hmac

from datetime import datetime, timezone

from app.extensions import db
from app.models.user import User
from app.models.mfa_credential import MFACredential


class MFARecoveryService:

    RECOVERY_CODE_COUNT = 10
    RECOVERY_CODE_LENGTH = 12

    @staticmethod
    def generate_recovery_code():
        """Generate a cryptographically secure recovery code."""

        alphabet = string.ascii_uppercase + string.digits

        return "".join(
            secrets.choice(alphabet)
            for _ in range(MFARecoveryService.RECOVERY_CODE_LENGTH)
        )

    @staticmethod
    def hash_code(code):
        """Hash recovery code before database storage."""

        return hashlib.sha256(
            code.encode("utf-8")
        ).hexdigest()

    @staticmethod
    def generate_recovery_codes(user_id):
        """Generate and store a new set of recovery codes."""

        user = db.session.get(User, user_id)

        if not user:
            raise ValueError("User not found.")

        credential = MFACredential.query.filter_by(
            user_id=user_id,
            is_enabled=True
        ).first()

        if not credential:
            raise ValueError("MFA is not enabled.")

        codes = [
            MFARecoveryService.generate_recovery_code()
            for _ in range(MFARecoveryService.RECOVERY_CODE_COUNT)
        ]

        hashed_codes = [
            MFARecoveryService.hash_code(code)
            for code in codes
        ]

        credential.recovery_codes = hashed_codes

        db.session.commit()

        # Plain codes are returned only once.
        return codes

    @staticmethod
    def verify_recovery_code(user_id, submitted_code):
        """Verify and consume a recovery code exactly once."""

        if not submitted_code:
            return False

        credential = MFACredential.query.filter_by(
            user_id=user_id,
            is_enabled=True
        ).with_for_update().first()

        if not credential:
            return False

        stored_codes = credential.recovery_codes or []

        submitted_hash = MFARecoveryService.hash_code(
            submitted_code.strip().upper()
        )

        for stored_hash in stored_codes:
            if hmac.compare_digest(
                stored_hash,
                submitted_hash
            ):
                credential.recovery_codes = [
                    code for code in stored_codes
                    if not hmac.compare_digest(
                        code,
                        stored_hash
                    )
                ]

                credential.last_verified_at = datetime.now(timezone.utc)

                db.session.commit()
                return True

        return False