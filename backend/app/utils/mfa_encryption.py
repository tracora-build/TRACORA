"""Fernet encryption of TOTP secrets with key identifiers and key rotation.

``MFA_ENCRYPTION_KEYS="kid_new:<fernet key>,kid_old:<fernet key>"`` - the *first* key encrypts,
all keys can decrypt. Ciphertexts are stored together with the key id so that rotation is an
explicit, auditable re-encryption (``flask rotate-mfa-keys``).
"""
from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken

from ..config import ConfigError, _list_specs


class MFAEncryptionError(RuntimeError):
    pass


class MFAEncryptor:
    def __init__(self, key_spec: str) -> None:
        specs = _list_specs(key_spec)
        if not specs:
            raise ConfigError("MFA_ENCRYPTION_KEYS is empty.")
        self._keys: dict[str, Fernet] = {}
        for kid, key in specs:
            try:
                self._keys[kid] = Fernet(key.encode())
            except (ValueError, TypeError) as exc:
                raise ConfigError(f"Invalid Fernet key for id '{kid}'.") from exc
        self.primary_key_id = specs[0][0]

    def encrypt(self, plaintext: str) -> tuple[str, str]:
        token = self._keys[self.primary_key_id].encrypt(plaintext.encode("utf-8")).decode("ascii")
        return self.primary_key_id, token

    def decrypt(self, key_id: str, token: str) -> str:
        fernet = self._keys.get(key_id)
        if fernet is None:
            raise MFAEncryptionError(f"Unknown MFA encryption key id '{key_id}'.")
        try:
            return fernet.decrypt(token.encode("ascii")).decode("utf-8")
        except InvalidToken as exc:
            raise MFAEncryptionError("MFA secret could not be decrypted (wrong key or tampering).") from exc

    def needs_rotation(self, key_id: str) -> bool:
        return key_id != self.primary_key_id

    @staticmethod
    def generate_key() -> str:
        return Fernet.generate_key().decode()
