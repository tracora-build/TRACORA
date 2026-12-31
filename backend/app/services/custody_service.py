"""Chain of custody: append-only, hash-chained per evidence item.

Callers must be inside the transaction that performs the evidence change so that the custody
entry and the change commit (or roll back) together.
"""
from __future__ import annotations

from sqlalchemy import select

from ..extensions import db
from ..models import ChainOfCustody, Evidence
from ..utils.hashing import GENESIS_HASH, canonical_json, format_timestamp, normalize_json, sha256_hex
from ..utils.security import utcnow


def evidence_state(evidence: Evidence) -> dict:
    return {
        "status": evidence.status,
        "custodian_id": str(evidence.current_custodian_id),
        "sha256": evidence.sha256,
    }


def _payload(entry: ChainOfCustody) -> dict:
    return {
        "evidence_id": str(entry.evidence_id), "case_id": str(entry.case_id), "sequence": entry.sequence,
        "actor_id": str(entry.actor_id), "action": entry.action, "previous_state": entry.previous_state,
        "new_state": entry.new_state, "hash_info": entry.hash_info,
        "transfer_id": str(entry.transfer_id) if entry.transfer_id else None,
        "verification": entry.verification, "timestamp": format_timestamp(entry.created_at),
    }


def compute_entry_hash(prev_hash: str, payload: dict) -> str:
    return sha256_hex(prev_hash.encode("ascii") + b"|" + canonical_json(payload))


def lock_evidence(evidence_id) -> Evidence | None:
    """Row-level lock serialising every custody-affecting operation on one evidence item."""
    return db.session.execute(
        select(Evidence).where(Evidence.id == evidence_id).with_for_update(of=Evidence)
    ).scalar_one_or_none()


def record_event(evidence: Evidence, actor_id, action: str, *, previous_state: dict | None = None,
                 new_state: dict | None = None, hash_info: dict | None = None, transfer_id=None,
                 verification: dict | None = None) -> ChainOfCustody:
    db.session.flush()
    db.session.execute(select(Evidence.id).where(Evidence.id == evidence.id).with_for_update())
    last = db.session.execute(
        select(ChainOfCustody.sequence, ChainOfCustody.entry_hash)
        .where(ChainOfCustody.evidence_id == evidence.id)
        .order_by(ChainOfCustody.sequence.desc()).limit(1)
    ).first()
    sequence = last.sequence + 1 if last else 1
    prev_hash = last.entry_hash if last else GENESIS_HASH
    entry = ChainOfCustody(
        evidence_id=evidence.id, case_id=evidence.case_id, sequence=sequence, actor_id=actor_id, action=action,
        previous_state=normalize_json(previous_state), new_state=normalize_json(new_state),
        hash_info=normalize_json(hash_info), transfer_id=transfer_id, verification=normalize_json(verification),
        created_at=utcnow(), prev_hash=prev_hash, entry_hash=GENESIS_HASH,
    )
    entry.entry_hash = compute_entry_hash(prev_hash, _payload(entry))
    db.session.add(entry)
    db.session.flush()
    return entry


def history_query(evidence_id):
    return ChainOfCustody.query.filter(ChainOfCustody.evidence_id == evidence_id)


def verify_chain(evidence_id) -> dict:
    entries = db.session.execute(
        select(ChainOfCustody).where(ChainOfCustody.evidence_id == evidence_id).order_by(ChainOfCustody.sequence)
    ).scalars().all()
    errors, prev_hash = [], GENESIS_HASH
    for index, entry in enumerate(entries, start=1):
        if entry.sequence != index:
            errors.append({"sequence": entry.sequence, "error": "sequence_gap"})
        if entry.prev_hash != prev_hash:
            errors.append({"sequence": entry.sequence, "error": "broken_link"})
        if compute_entry_hash(entry.prev_hash, _payload(entry)) != entry.entry_hash:
            errors.append({"sequence": entry.sequence, "error": "entry_hash_mismatch"})
        prev_hash = entry.entry_hash
    return {"evidence_id": str(evidence_id), "valid": not errors, "entries_checked": len(entries),
            "head_hash": prev_hash, "errors": errors, "verified_at": utcnow().isoformat()}
