"""Hashing and canonical-serialisation helpers (SHA-256 only)."""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import uuid
from datetime import date, datetime, timezone
from typing import Any, BinaryIO

GENESIS_HASH = "0" * 64


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_hex(text.encode("utf-8"))


def sha256_stream(stream: BinaryIO, chunk_size: int = 1024 * 1024) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    while True:
        chunk = stream.read(chunk_size)
        if not chunk:
            break
        digest.update(chunk)
        size += len(chunk)
    return digest.hexdigest(), size


def constant_time_equals(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def new_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def hash_token(token: str) -> str:
    """Opaque tokens are stored only as SHA-256 digests (they carry 256 bits of entropy)."""
    return sha256_text(token)


def format_timestamp(value: datetime) -> str:
    """Canonical UTC timestamp used inside every hash chain."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _default(value: Any):
    if isinstance(value, (uuid.UUID,)):
        return str(value)
    if isinstance(value, datetime):
        return format_timestamp(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, (set, frozenset)):
        return sorted(value)
    raise TypeError(f"Type {type(value)!r} is not canonically serialisable")


def canonical_json(obj: Any) -> bytes:
    """Deterministic JSON: sorted keys, no whitespace, UTF-8, no NaN."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False, default=_default).encode("utf-8")


def normalize_json(obj: Any) -> Any:
    """Round-trip through canonical JSON so in-memory values equal what PostgreSQL returns."""
    return json.loads(canonical_json(obj)) if obj is not None else None
