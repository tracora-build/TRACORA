from cryptography.fernet import Fernet, InvalidToken
from flask import current_app


class MFAEncryption:

    @staticmethod
    def _get_cipher():
        key = current_app.config.get("MFA_ENCRYPTION_KEY")

        if not key:
            raise RuntimeError("MFA encryption key is not configured.")

        try:
            return Fernet(key.encode("utf-8"))
        except Exception as exc:
            raise RuntimeError("Invalid MFA encryption key.") from exc

    @staticmethod
    def encrypt_secret(secret):
        if not secret:
            raise ValueError("MFA secret is required.")

        cipher = MFAEncryption._get_cipher()

        encrypted = cipher.encrypt(secret.encode("utf-8"))

        return encrypted.decode("utf-8")

    @staticmethod
    def decrypt_secret(encrypted_secret):
        if not encrypted_secret:
            raise ValueError("Encrypted MFA secret is required.")

        cipher = MFAEncryption._get_cipher()

        try:
            decrypted = cipher.decrypt(
                encrypted_secret.encode("utf-8")
            )

            return decrypted.decode("utf-8")

        except InvalidToken:
            raise ValueError(
                "Unable to decrypt MFA secret. Check encryption key."
            )