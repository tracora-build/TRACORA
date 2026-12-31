#!/usr/bin/env python3
"""Generate fresh secrets for TRACORA. Prints ``KEY=value`` lines for your secret manager.

Nothing is written to disk. Never commit the output.   Usage: python scripts/generate_keys.py [--kid-suffix 2026a]
"""
from __future__ import annotations

import argparse
import base64
import secrets

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--kid-suffix", default=secrets.token_hex(3), help="key id suffix, e.g. 2026a")
    args = parser.parse_args()
    private = Ed25519PrivateKey.generate()
    raw_private = private.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                                        serialization.NoEncryption())
    raw_public = private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    print("# --- TRACORA secrets (store in your secret manager; do NOT commit) ---")
    print(f"SECRET_KEY={secrets.token_urlsafe(64)}")
    print(f"JWT_SECRET_KEY={secrets.token_urlsafe(64)}")
    print(f"RECOVERY_CODE_PEPPER={secrets.token_urlsafe(48)}")
    print(f"MFA_ENCRYPTION_KEYS=mfa-{args.kid_suffix}:{Fernet.generate_key().decode()}")
    print(f"AUDIT_SIGNING_KEYS=audit-{args.kid_suffix}:{base64.b64encode(raw_private).decode()}")
    print("# --- public key for external verification (safe to share) ---")
    print(f"# audit public key: audit-{args.kid_suffix}:{base64.b64encode(raw_public).decode()}")
    print("# Rotation: PREPEND the new 'kid:key' to MFA_ENCRYPTION_KEYS / AUDIT_SIGNING_KEYS and keep old entries")
    print("# until `flask rotate-mfa-keys` has run (MFA) or forever (audit keys are needed to verify old signatures).")


if __name__ == "__main__":
    main()
