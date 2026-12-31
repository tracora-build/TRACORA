"""Ed25519 signing with key identifiers (audit checkpoints, audit exports, reports)."""
from __future__ import annotations

import base64
import binascii

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from ..config import ConfigError, _list_specs


def generate_private_key_b64() -> str:
    raw = Ed25519PrivateKey.generate().private_bytes(
        serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption()
    )
    return base64.b64encode(raw).decode()


def public_key_b64(private: Ed25519PrivateKey) -> str:
    raw = private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.b64encode(raw).decode()


class SigningKeyRing:
    """First key signs; all keys (including retired ones) verify."""

    def __init__(self, key_spec: str) -> None:
        specs = _list_specs(key_spec)
        if not specs:
            raise ConfigError("AUDIT_SIGNING_KEYS is empty.")
        self._private: dict[str, Ed25519PrivateKey] = {}
        for kid, raw_b64 in specs:
            try:
                self._private[kid] = Ed25519PrivateKey.from_private_bytes(base64.b64decode(raw_b64, validate=True))
            except (ValueError, binascii.Error) as exc:
                raise ConfigError(f"Invalid Ed25519 private key for id '{kid}'.") from exc
        self.active_key_id = specs[0][0]

    def sign(self, data: bytes) -> tuple[str, str]:
        signature = self._private[self.active_key_id].sign(data)
        return self.active_key_id, base64.b64encode(signature).decode()

    def verify(self, key_id: str, data: bytes, signature_b64: str) -> bool:
        private = self._private.get(key_id)
        if private is None:
            return False
        try:
            private.public_key().verify(base64.b64decode(signature_b64), data)
            return True
        except (InvalidSignature, binascii.Error, ValueError):
            return False

    def public_keys(self) -> dict[str, str]:
        return {kid: public_key_b64(key) for kid, key in self._private.items()}


def verify_with_public_key(public_b64: str, data: bytes, signature_b64: str) -> bool:
    try:
        Ed25519PublicKey.from_public_bytes(base64.b64decode(public_b64)).verify(base64.b64decode(signature_b64), data)
        return True
    except (InvalidSignature, binascii.Error, ValueError):
        return False
