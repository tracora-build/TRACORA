import hashlib
import hmac
import secrets
import string

import pyotp


class SecurityUtils:

    TOKEN_LENGTH = 32

    @staticmethod
    def generate_secure_token(length=TOKEN_LENGTH):
        """Generate a cryptographically secure random token."""

        return secrets.token_urlsafe(length)

    @staticmethod
    def generate_numeric_otp(length=6):
        """Generate a secure numeric OTP."""

        return "".join(
            secrets.choice(string.digits)
            for _ in range(length)
        )

    @staticmethod
    def hash_token(token):
        """Generate SHA-256 hash of a token."""

        if not token:
            raise ValueError("Token is required.")

        return hashlib.sha256(
            token.encode("utf-8")
        ).hexdigest()

    @staticmethod
    def verify_token(token, stored_hash):
        """Compare token hash securely."""

        if not token or not stored_hash:
            return False

        calculated_hash = SecurityUtils.hash_token(token)

        return hmac.compare_digest(
            calculated_hash,
            stored_hash
        )

    @staticmethod
    def generate_totp_secret():
        """Generate a secret for authenticator-based MFA."""

        return pyotp.random_base32()

    @staticmethod
    def generate_totp_uri(secret, email, issuer="TRACEBACK"):
        """Generate authenticator provisioning URI."""

        totp = pyotp.TOTP(secret)

        return totp.provisioning_uri(
            name=email,
            issuer_name=issuer
        )

    @staticmethod
    def verify_totp(secret, otp):
        """Verify TOTP with a one-step time window."""

        if not secret or not otp:
            return False

        totp = pyotp.TOTP(secret)

        return totp.verify(
            str(otp),
            valid_window=1
        )