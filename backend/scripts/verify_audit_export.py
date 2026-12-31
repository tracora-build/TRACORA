#!/usr/bin/env python3
"""Offline verification of a TRACORA signed audit export.

Depends only on the ``cryptography`` package - not on the TRACORA code base or database - so an
external auditor can run it independently.

Checks
  1. Ed25519 signature of the whole export bundle.
  2. Every entry hash and every ``prev_hash`` link (hash chain continuity).
  3. Every embedded checkpoint: signature, and that its chain hash equals the entry it points at.

IMPORTANT: pass ``--public-key kid:BASE64`` obtained out-of-band. Keys embedded inside the bundle only
prove internal consistency; they cannot prove who produced the bundle.

Usage:  python scripts/verify_audit_export.py export.json [--public-key kid:BASE64]
Exit status: 0 = verified, 1 = verification failed, 2 = usage / input error.
"""
from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import json
import sys

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

GENESIS_HASH = "0" * 64
PAYLOAD_FIELDS = ("event_type", "category", "outcome", "actor_id", "ip_address", "user_agent", "request_id",
                  "resource_type", "resource_id", "case_id", "details", "created_at")


def canonical_json(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode()


def entry_hash(prev_hash: str, entry: dict) -> str:
    payload = {key: entry.get(key) for key in PAYLOAD_FIELDS}
    return hashlib.sha256(prev_hash.encode("ascii") + b"|" + canonical_json(payload)).hexdigest()


def _verify_signature(public_b64: str, data: bytes, signature_b64: str) -> bool:
    try:
        Ed25519PublicKey.from_public_bytes(base64.b64decode(public_b64)).verify(base64.b64decode(signature_b64), data)
        return True
    except (InvalidSignature, binascii.Error, ValueError):
        return False


def verify_bundle(bundle: dict, trusted_keys: dict[str, str] | None = None) -> tuple[bool, list[str]]:
    errors: list[str] = []
    if bundle.get("format") != "tracora-audit-export-v1":
        return False, ["unsupported export format"]
    keys = trusted_keys or bundle.get("public_keys", {})
    seal = bundle.get("export_signature") or {}
    body = {k: v for k, v in bundle.items() if k != "export_signature"}
    public = keys.get(seal.get("key_id", ""))
    if public is None:
        errors.append(f"unknown export signing key id {seal.get('key_id')!r}")
    elif not _verify_signature(public, canonical_json(body), seal.get("signature", "")):
        errors.append("export signature is INVALID (bundle modified or wrong key)")

    entries = bundle.get("entries", [])
    by_id = {}
    expected_prev = None
    for index, entry in enumerate(entries):
        if index == 0:
            expected_prev = GENESIS_HASH if entry["id"] == 1 else entry["prev_hash"]  # partial export: anchor
        if entry["prev_hash"] != expected_prev:
            errors.append(f"entry {entry['id']}: broken chain link")
        if entry_hash(entry["prev_hash"], entry) != entry["entry_hash"]:
            errors.append(f"entry {entry['id']}: entry hash mismatch (content altered)")
        expected_prev = entry["entry_hash"]
        by_id[entry["id"]] = entry

    for cp in bundle.get("checkpoints", []):
        message = f"tracora-audit-checkpoint-v1|{cp['last_log_id']}|{cp['entries_count']}|{cp['chain_hash']}".encode()
        public = keys.get(cp["key_id"])
        if public is None or not _verify_signature(public, message, cp["signature"]):
            errors.append(f"checkpoint {cp['id']}: invalid signature")
        target = by_id.get(cp["last_log_id"])
        if target is not None and target["entry_hash"] != cp["chain_hash"]:
            errors.append(f"checkpoint {cp['id']}: chain hash does not match entry {cp['last_log_id']}")
    return not errors, errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("bundle", help="path to the exported JSON file (the 'data' object or the full API response)")
    parser.add_argument("--public-key", action="append", default=[], metavar="KID:BASE64",
                        help="trusted Ed25519 public key (repeatable); strongly recommended")
    args = parser.parse_args()
    try:
        with open(args.bundle, encoding="utf-8") as handle:
            bundle = json.load(handle)
        bundle = bundle.get("data", bundle) if "entries" not in bundle else bundle
        trusted = dict(item.split(":", 1) for item in args.public_key) or None
    except (OSError, ValueError) as exc:
        print(f"error: cannot read input: {exc}", file=sys.stderr)
        return 2
    ok, errors = verify_bundle(bundle, trusted)
    print(f"entries: {len(bundle.get('entries', []))}, checkpoints: {len(bundle.get('checkpoints', []))}")
    if trusted is None:
        print("warning: no --public-key given; only internal consistency was verified", file=sys.stderr)
    if ok:
        print("RESULT: export VERIFIED")
        return 0
    print("RESULT: VERIFICATION FAILED")
    for error in errors:
        print(f" - {error}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
