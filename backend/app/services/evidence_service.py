"""Evidence retrieval, status management, integrity verification and signed download URLs."""
from __future__ import annotations

from datetime import timedelta

from flask import current_app
from sqlalchemy import or_, select

from ..errors import ConflictError, NotFoundError, PermissionDenied, ValidationError
from ..extensions import db
from ..models import Evidence, User
from ..models.evidence import STATUS_TRANSITIONS
from ..utils.hashing import sha256_hex
from ..utils.responses import apply_sort, like_pattern
from ..utils.security import sanitize_filename, utcnow
from . import audit_service, case_service, custody_service, storage_service
from .storage_service import StorageNotFound

MANUAL_TARGETS = {"acquired", "under_analysis", "quarantined", "archived", "released"}
LEAD_ONLY_TARGETS = {"quarantined", "archived", "released"}


def load_evidence(user: User, evidence_id, capability: str, *, lock: bool = False):
    """Return ``(evidence, access)``; unknown or unauthorised evidence both yield 404."""
    evidence = custody_service.lock_evidence(evidence_id) if lock else db.session.get(Evidence, evidence_id)
    if evidence is None:
        raise NotFoundError("Evidence not found.")
    access = case_service.authorize_case(user, evidence.case_id, capability)
    return evidence, access


def list_query(user: User, case_id, *, status=None, q=None, is_derivative=None, custodian_id=None):
    case_service.authorize_case(user, case_id, "evidence:read")
    query = Evidence.query.filter(Evidence.case_id == case_id)
    if status:
        query = query.filter(Evidence.status == status)
    if custodian_id:
        query = query.filter(Evidence.current_custodian_id == custodian_id)
    if is_derivative is not None:
        query = query.filter(Evidence.parent_id.isnot(None) if is_derivative else Evidence.parent_id.is_(None))
    if q:
        pattern = like_pattern(q)
        query = query.filter(or_(Evidence.title.ilike(pattern, escape="\\"),
                                 Evidence.original_filename.ilike(pattern, escape="\\"),
                                 Evidence.evidence_number.ilike(pattern, escape="\\"),
                                 Evidence.sha256 == q.lower()))
    return apply_sort(query, {"acquired_at": Evidence.acquired_at, "title": Evidence.title,
                              "size_bytes": Evidence.size_bytes, "status": Evidence.status,
                              "evidence_number": Evidence.evidence_number}, "-acquired_at")


def update_details(user: User, evidence_id, data: dict) -> Evidence:
    evidence, _ = load_evidence(user, evidence_id, "evidence:update", lock=True)
    case_service.authorize_case(user, evidence.case_id, "evidence:update")  # re-check incl. writability
    before = {k: getattr(evidence, k) for k in data}
    if all(before[k] == v for k, v in data.items()):
        return evidence
    for key, value in data.items():
        setattr(evidence, key, value)
    custody_service.record_event(evidence, user.id, "metadata_updated", previous_state=before, new_state=data,
                                 hash_info={"sha256": evidence.sha256})
    audit_service.record("evidence.updated", category="evidence", actor_id=user.id, resource_type="evidence",
                         resource_id=evidence.id, case_id=evidence.case_id, details={"fields": sorted(data)})
    db.session.commit()
    return evidence


def change_status(user: User, evidence_id, new_status: str, reason: str, *, step_up_ok: bool) -> Evidence:
    if new_status not in MANUAL_TARGETS:
        raise ValidationError(details={"status": f"Status cannot be set manually. Allowed: {sorted(MANUAL_TARGETS)}"})
    capability = "evidence:archive" if new_status in {"archived", "released"} else (
        "evidence:status" if new_status == "quarantined" else "evidence:update")
    evidence, _ = load_evidence(user, evidence_id, capability, lock=True)
    case_service.authorize_case(user, evidence.case_id, capability)
    if new_status in {"archived", "released"} and not step_up_ok:
        from ..errors import StepUpRequired
        raise StepUpRequired()
    if new_status not in STATUS_TRANSITIONS.get(evidence.status, set()):
        raise ConflictError(f"Cannot change status from '{evidence.status}' to '{new_status}'.",
                            code="invalid_status_transition")
    if new_status in {"archived", "released"}:
        from .transfer_service import has_pending_transfer
        if has_pending_transfer(evidence.id):
            raise ConflictError("Resolve the pending transfer first.", code="transfer_pending")
    previous = custody_service.evidence_state(evidence)
    evidence.status = new_status
    custody_service.record_event(evidence, user.id, "status_changed", previous_state=previous,
                                 new_state=custody_service.evidence_state(evidence),
                                 hash_info={"sha256": evidence.sha256}, verification={"reason": reason})
    audit_service.record("evidence.status_changed", category="evidence", actor_id=user.id, resource_type="evidence",
                         resource_id=evidence.id, case_id=evidence.case_id,
                         details={"from": previous["status"], "to": new_status, "reason": reason})
    db.session.commit()
    return evidence


def verify_integrity(user: User, evidence_id) -> dict:
    """Re-hash the stored object and compare with the SHA-256 recorded at acquisition."""
    evidence, _ = load_evidence(user, evidence_id, "evidence:verify", lock=True)
    return _verify_locked(user, evidence)


def _verify_locked(user: User, evidence: Evidence) -> dict:
    storage = storage_service.get_storage()
    actual_hash, actual_size, error = None, None, None
    try:
        data = storage.download(evidence.storage_path)
        actual_hash, actual_size = sha256_hex(data), len(data)
    except StorageNotFound:
        error = "stored_object_missing"
    ok = error is None and actual_hash == evidence.sha256 and actual_size == evidence.size_bytes
    result = {"ok": ok, "algorithm": "SHA-256", "expected_sha256": evidence.sha256, "actual_sha256": actual_hash,
              "expected_size": evidence.size_bytes, "actual_size": actual_size, "error": error,
              "verified_at": utcnow().isoformat()}
    previous = custody_service.evidence_state(evidence)
    evidence.last_verified_at, evidence.last_verification_ok = utcnow(), ok
    if ok and evidence.status == "acquired":
        evidence.status = "verified"
    elif not ok and evidence.status not in ("archived", "released"):
        evidence.status = "integrity_failed"
    custody_service.record_event(evidence, user.id, "integrity_verified" if ok else "integrity_failed",
                                 previous_state=previous, new_state=custody_service.evidence_state(evidence),
                                 hash_info={"sha256": evidence.sha256}, verification=result)
    audit_service.record("evidence.integrity_verified" if ok else "evidence.integrity_failed",
                         category="evidence" if ok else "security", outcome="success" if ok else "failure",
                         actor_id=user.id, resource_type="evidence", resource_id=evidence.id,
                         case_id=evidence.case_id, details={"ok": ok, "error": error})
    db.session.commit()
    return result


def issue_download_url(user: User, evidence_id) -> dict:
    evidence, access = load_evidence(user, evidence_id, "evidence:download", lock=True)
    if evidence.status in ("quarantined", "integrity_failed") and access.role != "lead":
        audit_service.record("evidence.download_denied", category="security", outcome="denied", actor_id=user.id,
                             resource_type="evidence", resource_id=evidence.id, case_id=evidence.case_id,
                             details={"status": evidence.status}, commit=True)
        raise PermissionDenied(f"Evidence in status '{evidence.status}' can only be accessed by a case lead.",
                               code="evidence_restricted")
    ttl = current_app.config["SIGNED_URL_TTL_SECONDS"]
    url = storage_service.get_storage().signed_url(evidence.storage_path, ttl,
                                                   download_name=sanitize_filename(evidence.original_filename))
    custody_service.record_event(evidence, user.id, "access_granted", hash_info={"sha256": evidence.sha256},
                                 verification={"method": "signed_url", "ttl_seconds": ttl})
    audit_service.record("evidence.download_url_issued", category="evidence", actor_id=user.id,
                         resource_type="evidence", resource_id=evidence.id, case_id=evidence.case_id,
                         details={"ttl_seconds": ttl})
    db.session.commit()
    return {"url": url, "expires_in": ttl, "expires_at": (utcnow() + timedelta(seconds=ttl)).isoformat(),
            "filename": evidence.original_filename, "sha256": evidence.sha256, "size_bytes": evidence.size_bytes}


def derivatives_query(user: User, evidence_id):
    evidence, _ = load_evidence(user, evidence_id, "evidence:read")
    return Evidence.query.filter(Evidence.parent_id == evidence.id).order_by(Evidence.acquired_at)


def select_evidence_for_case(case_id) -> list[Evidence]:
    return db.session.execute(select(Evidence).where(Evidence.case_id == case_id)
                              .order_by(Evidence.acquired_at)).scalars().all()
