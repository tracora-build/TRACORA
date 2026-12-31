"""Hash-chained audit trail with Ed25519-signed checkpoints and signed exports.

Design
------
* Each entry stores ``prev_hash`` and ``entry_hash = SHA256(prev_hash | canonical_json(payload))``.
* Writers serialise on a transaction-scoped PostgreSQL advisory lock, so the chain is linear even
  under concurrency, and the audit row commits atomically with the business operation it describes.
* ``audit_logs`` is append-only at the database level (triggers). Checkpoints sign the head of the
  chain with Ed25519, so removal/rewrite of history is detectable even by someone who can bypass
  the triggers (database owner) - unless they also hold the signing key.
"""
from __future__ import annotations

import logging
from typing import Any

from flask import current_app, g, has_request_context
from sqlalchemy import func, select, text

from ..extensions import db
from ..models import AuditCheckpoint, AuditLog
from ..utils.hashing import GENESIS_HASH, canonical_json, normalize_json, sha256_hex
from ..utils.security import get_client_ip, get_user_agent, utcnow

logger = logging.getLogger("tracora.audit")

AUDIT_LOCK_KEY = 0x54524143  # arbitrary, stable advisory-lock id ("TRAC")
EXPORT_MAX_ENTRIES = 10_000
_SENSITIVE_KEYS = {"password", "new_password", "current_password", "token", "secret", "code", "otp",
                   "authorization", "refresh_token", "access_token", "recovery_code", "mfa_token"}


def _scrub(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: ("[REDACTED]" if str(k).lower() in _SENSITIVE_KEYS else _scrub(v)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_scrub(v) for v in value]
    return value


def compute_entry_hash(prev_hash: str, payload: dict) -> str:
    return sha256_hex(prev_hash.encode("ascii") + b"|" + canonical_json(payload))


def lock_chain() -> None:
    db.session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": AUDIT_LOCK_KEY})


def record(event_type: str, *, category: str, outcome: str = "success", actor_id=None,
           resource_type: str | None = None, resource_id=None, case_id=None,
           details: dict | None = None, commit: bool = False) -> AuditLog:
    """Append an audit entry inside the caller's transaction (``commit=True`` to persist immediately)."""
    lock_chain()
    prev_hash = db.session.execute(
        select(AuditLog.entry_hash).order_by(AuditLog.id.desc()).limit(1)
    ).scalar() or GENESIS_HASH
    entry = AuditLog(
        event_type=event_type, category=category, outcome=outcome, actor_id=actor_id,
        ip_address=get_client_ip() if has_request_context() else None,
        user_agent=get_user_agent() if has_request_context() else None,
        request_id=getattr(g, "request_id", None) if has_request_context() else None,
        resource_type=resource_type, resource_id=str(resource_id) if resource_id is not None else None,
        case_id=case_id, details=normalize_json(_scrub(details or {})),
        created_at=utcnow(), prev_hash=prev_hash, entry_hash=GENESIS_HASH,
    )
    entry.entry_hash = compute_entry_hash(prev_hash, entry.hash_payload())
    db.session.add(entry)
    db.session.flush()
    if commit:
        db.session.commit()
    return entry


def _keyring():
    return current_app.extensions["tracora_signing"]


def verify_chain() -> dict:
    """Verify every link, every entry hash and every signed checkpoint."""
    errors: list[dict] = []
    prev_hash, checked, last_id = GENESIS_HASH, 0, 0
    while True:
        batch = db.session.execute(
            select(AuditLog).where(AuditLog.id > last_id).order_by(AuditLog.id).limit(1000)
        ).scalars().all()
        if not batch:
            break
        for entry in batch:
            if entry.prev_hash != prev_hash:
                errors.append({"entry_id": entry.id, "error": "broken_link"})
            if compute_entry_hash(entry.prev_hash, entry.hash_payload()) != entry.entry_hash:
                errors.append({"entry_id": entry.id, "error": "entry_hash_mismatch"})
            prev_hash = entry.entry_hash
            last_id = entry.id
            checked += 1
        db.session.expire_all()
    checkpoints = db.session.execute(select(AuditCheckpoint).order_by(AuditCheckpoint.id)).scalars().all()
    for cp in checkpoints:
        entry = db.session.get(AuditLog, cp.last_log_id)
        if entry is None:
            errors.append({"checkpoint_id": cp.id, "error": "checkpoint_entry_missing"})
        elif entry.entry_hash != cp.chain_hash:
            errors.append({"checkpoint_id": cp.id, "error": "checkpoint_hash_mismatch"})
        count = db.session.execute(select(func.count(AuditLog.id)).where(AuditLog.id <= cp.last_log_id)).scalar()
        if count != cp.entries_count:
            errors.append({"checkpoint_id": cp.id, "error": "entries_removed_before_checkpoint"})
        message = AuditCheckpoint.signing_message(cp.last_log_id, cp.entries_count, cp.chain_hash)
        if not _keyring().verify(cp.key_id, message, cp.signature):
            errors.append({"checkpoint_id": cp.id, "error": "invalid_signature"})
    return {"valid": not errors, "entries_checked": checked, "checkpoints_checked": len(checkpoints),
            "head_hash": prev_hash, "errors": errors[:100], "verified_at": utcnow().isoformat()}


def create_checkpoint(actor_id=None) -> AuditCheckpoint | None:
    lock_chain()
    last = db.session.execute(select(AuditLog).order_by(AuditLog.id.desc()).limit(1)).scalar_one_or_none()
    if last is None:
        return None
    existing = db.session.execute(
        select(AuditCheckpoint).where(AuditCheckpoint.last_log_id == last.id)
    ).scalar_one_or_none()
    if existing:
        db.session.rollback()
        return existing
    count = db.session.execute(select(func.count(AuditLog.id))).scalar()
    key_id, signature = _keyring().sign(AuditCheckpoint.signing_message(last.id, count, last.entry_hash))
    checkpoint = AuditCheckpoint(last_log_id=last.id, entries_count=count, chain_hash=last.entry_hash,
                                 signature=signature, key_id=key_id, created_by=actor_id)
    db.session.add(checkpoint)
    db.session.flush()
    record("audit.checkpoint_created", category="audit", actor_id=actor_id, resource_type="audit_checkpoint",
           resource_id=checkpoint.id, details={"last_log_id": last.id, "entries_count": count, "key_id": key_id})
    db.session.commit()
    return checkpoint


def export_bundle(actor_id, *, from_id: int = 1, limit: int = 1000) -> dict:
    """Signed export. Verify offline with ``scripts/verify_audit_export.py``."""
    limit = max(1, min(limit, EXPORT_MAX_ENTRIES))
    entries = db.session.execute(
        select(AuditLog).where(AuditLog.id >= from_id).order_by(AuditLog.id).limit(limit)
    ).scalars().all()
    checkpoints: list[AuditCheckpoint] = []
    if entries:
        checkpoints = db.session.execute(
            select(AuditCheckpoint).where(AuditCheckpoint.last_log_id.between(entries[0].id, entries[-1].id))
            .order_by(AuditCheckpoint.id)
        ).scalars().all()
    bundle = {
        "format": "tracora-audit-export-v1",
        "exported_at": utcnow().isoformat(),
        "exported_by": str(actor_id),
        "genesis_hash": GENESIS_HASH,
        "entries": [e.to_dict() for e in entries],
        "checkpoints": [c.to_dict() for c in checkpoints],
        "public_keys": _keyring().public_keys(),
    }
    key_id, signature = _keyring().sign(canonical_json(bundle))
    bundle["export_signature"] = {"key_id": key_id, "algorithm": "Ed25519", "signature": signature}
    record("audit.exported", category="audit", actor_id=actor_id, details={
        "from_id": from_id, "entries": len(entries), "key_id": key_id})
    db.session.commit()
    return bundle


def query_entries(*, actor_id=None, category=None, event_type=None, outcome=None, case_id=None,
                  since=None, until=None):
    query = AuditLog.query
    if actor_id:
        query = query.filter(AuditLog.actor_id == actor_id)
    if category:
        query = query.filter(AuditLog.category == category)
    if event_type:
        query = query.filter(AuditLog.event_type == event_type)
    if outcome:
        query = query.filter(AuditLog.outcome == outcome)
    if case_id:
        query = query.filter(AuditLog.case_id == case_id)
    if since:
        query = query.filter(AuditLog.created_at >= since)
    if until:
        query = query.filter(AuditLog.created_at <= until)
    return query
