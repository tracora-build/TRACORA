"""Evidence acquisition pipeline.

validate -> hash -> scan -> store+verify in the vault -> single DB transaction
(evidence, metadata, custody entry, audit entry, storage-object link).
Original evidence is never modified; derivatives are separate evidence rows pointing to the original.
"""
from __future__ import annotations

import logging
import secrets
import uuid

from flask import current_app
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from werkzeug.datastructures import FileStorage

from ..errors import ConflictError, ServiceUnavailable, ValidationError
from ..extensions import db
from ..models import Evidence, EvidenceMetadata, StorageObject, User
from ..utils.hashing import sha256_hex
from ..utils.security import sanitize_filename, utcnow
from ..utils.validation import validate_evidence_file
from . import audit_service, case_service, custody_service, evidence_service, malware_scan_service, storage_service

logger = logging.getLogger("tracora.acquisition")
METADATA_FIELDS = ("source_device", "acquisition_method", "acquisition_tool", "tool_version",
                   "collection_location", "collected_at", "notes")


def _read_upload(upload: FileStorage | None) -> bytes:
    if upload is None or not upload.filename:
        raise ValidationError(details={"file": "A file is required (multipart field 'file')."})
    limit = current_app.config["MAX_UPLOAD_BYTES"]
    data = upload.stream.read(limit + 1)
    if len(data) > limit:
        raise ValidationError(f"The file exceeds the maximum size of {limit} bytes.", code="payload_too_large",
                              status_code=413, details={"max_bytes": limit})
    return data


def acquire_evidence(user: User, case_id, upload: FileStorage | None, fields: dict,
                     parent: Evidence | None = None) -> Evidence:
    access = case_service.authorize_case(user, case_id, "evidence:upload")
    case = access.case
    data = _read_upload(upload)
    original_name = "".join(ch for ch in upload.filename.replace("\\", "/").split("/")[-1] if ch.isprintable())[:255]
    stored_name = sanitize_filename(original_name)
    content_type = validate_evidence_file(stored_name, upload.mimetype, data)
    digest = sha256_hex(data)

    if parent is None:
        duplicate = db.session.execute(select(Evidence.id).where(
            Evidence.case_id == case.id, Evidence.sha256 == digest, Evidence.parent_id.is_(None))).scalar_one_or_none()
        if duplicate:
            raise ConflictError("This evidence (same SHA-256) is already registered in the case.",
                                code="duplicate_evidence", details={"evidence_id": str(duplicate)})
    elif digest == parent.sha256:
        raise ValidationError("A derivative must differ from the original evidence.",
                              details={"file": "SHA-256 equals the original."})

    scan_status, scan_detail = malware_scan_service.scan_bytes(data)
    if scan_status == "infected":
        audit_service.record("evidence.malware_detected", category="security", outcome="denied", actor_id=user.id,
                             case_id=case.id, details={"signature": scan_detail, "sha256": digest}, commit=True)
        raise ValidationError("Malware was detected; the file was not stored.", code="malware_detected",
                              details={"signature": scan_detail})

    evidence_id = uuid.uuid4()
    path = f"cases/{case.id}/{evidence_id}/{stored_name}"
    storage = storage_service.get_storage()
    storage_service.store_object(path, data, digest, content_type)
    try:
        evidence = Evidence(
            id=evidence_id, evidence_number=f"EV-{utcnow().year}-{secrets.token_hex(4).upper()}", case_id=case.id,
            parent_id=parent.id if parent else None, title=fields.get("title") or stored_name,
            description=fields.get("description", ""), original_filename=original_name[:255],
            stored_filename=stored_name, content_type=content_type, size_bytes=len(data), sha256=digest,
            storage_bucket=storage.bucket, storage_path=path, status="acquired", scan_status=scan_status,
            scan_detail=scan_detail, derivation_note=fields.get("derivation_note") if parent else None,
            acquired_by=user.id, current_custodian_id=user.id, acquired_at=utcnow())
        db.session.add(evidence)
        db.session.flush()
        db.session.add(EvidenceMetadata(evidence_id=evidence.id, **{k: fields.get(k) for k in METADATA_FIELDS}))
        hash_info = {"algorithm": "SHA-256", "sha256": digest, "size_bytes": len(data)}
        if parent:
            custody_service.lock_evidence(parent.id)
            custody_service.record_event(parent, user.id, "derivative_created", hash_info={"sha256": parent.sha256},
                                         new_state={"derivative_id": str(evidence.id), "derivative_sha256": digest})
        custody_service.record_event(
            evidence, user.id, "acquired", new_state=custody_service.evidence_state(evidence),
            hash_info=hash_info, verification={"upload_verified": True, "scan_status": scan_status,
                                               "parent_id": str(parent.id) if parent else None})
        record = db.session.execute(select(StorageObject).where(StorageObject.path == path)).scalar_one()
        record.state, record.evidence_id = "committed", evidence.id
        audit_service.record("evidence.derivative_acquired" if parent else "evidence.acquired", category="evidence",
                             actor_id=user.id, resource_type="evidence", resource_id=evidence.id, case_id=case.id,
                             details={"evidence_number": evidence.evidence_number, "sha256": digest,
                                      "size_bytes": len(data), "parent_id": str(parent.id) if parent else None})
        db.session.commit()
    except IntegrityError as exc:
        storage_service.abort_object(path)
        raise ConflictError("The evidence conflicts with an existing record.", code="duplicate_evidence") from exc
    except Exception:
        logger.exception("acquisition_db_failure")
        storage_service.abort_object(path)
        raise
    return evidence


def create_derivative(user: User, parent_id, upload: FileStorage | None, fields: dict) -> Evidence:
    parent, _ = evidence_service.load_evidence(user, parent_id, "evidence:upload")
    if parent.status in ("quarantined", "integrity_failed"):
        raise ConflictError("Derivatives cannot be created from quarantined or integrity-failed evidence.",
                            code="evidence_restricted")
    return acquire_evidence(user, parent.case_id, upload, fields, parent=parent)


__all__ = ["acquire_evidence", "create_derivative", "ServiceUnavailable"]
