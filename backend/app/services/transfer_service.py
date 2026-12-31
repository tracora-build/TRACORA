"""Evidence custody transfers (push = offer, pull = request) with concurrency-safe handling.

Concurrency: every operation first takes ``SELECT ... FOR UPDATE`` on the evidence row, which
serialises competing transfers; a partial unique index (one ``pending`` transfer per evidence)
is the database-level backstop.
"""
from __future__ import annotations

from datetime import timedelta

from flask import current_app
from sqlalchemy import func, select

from ..errors import ConflictError, NotFoundError, PermissionDenied
from ..extensions import db
from ..models import CaseMembership, Evidence, EvidenceTransfer, User
from ..utils.security import utcnow
from . import audit_service, case_service, custody_service

NON_TRANSFERABLE = ("archived", "released", "quarantined")


def has_pending_transfer(evidence_id) -> bool:
    return bool(db.session.execute(select(func.count(EvidenceTransfer.id)).where(
        EvidenceTransfer.evidence_id == evidence_id, EvidenceTransfer.status == "pending")).scalar())


def _expire_if_needed(evidence: Evidence, actor_id) -> None:
    """Mark a stale pending transfer expired (with a custody entry) so a new one can be created."""
    stale = db.session.execute(select(EvidenceTransfer).where(
        EvidenceTransfer.evidence_id == evidence.id, EvidenceTransfer.status == "pending",
        EvidenceTransfer.expires_at <= utcnow()).with_for_update(of=EvidenceTransfer)).scalar_one_or_none()
    if stale:
        stale.status, stale.responded_at = "expired", utcnow()
        custody_service.record_event(evidence, actor_id, "transfer_cancelled", transfer_id=stale.id,
                                     verification={"reason": "expired"},
                                     hash_info={"sha256": evidence.sha256})
        db.session.flush()


def create_transfer(user: User, evidence_id, *, kind: str, to_user_id, reason: str) -> EvidenceTransfer:
    evidence = custody_service.lock_evidence(evidence_id)
    if evidence is None:
        raise NotFoundError("Evidence not found.")
    case_service.authorize_case(user, evidence.case_id, "evidence:transfer")
    if evidence.status in NON_TRANSFERABLE:
        raise ConflictError(f"Evidence in status '{evidence.status}' cannot be transferred.",
                            code="evidence_not_transferable")
    _expire_if_needed(evidence, user.id)
    if has_pending_transfer(evidence.id):
        raise ConflictError("A transfer for this evidence is already pending.", code="transfer_pending")
    if kind == "push":
        if evidence.current_custodian_id != user.id:
            audit_service.record("transfer.denied_not_custodian", category="security", outcome="denied",
                                 actor_id=user.id, resource_type="evidence", resource_id=evidence.id,
                                 case_id=evidence.case_id, commit=True)
            raise PermissionDenied("Only the current custodian can transfer this evidence.", code="not_custodian")
        from_id, target_id = user.id, to_user_id
    else:
        from_id, target_id = evidence.current_custodian_id, user.id
        if from_id == user.id:
            raise ConflictError("You already hold custody of this evidence.", code="already_custodian")
    if target_id == from_id:
        raise ConflictError("The recipient already holds custody.", code="already_custodian")
    target = db.session.get(User, target_id)
    membership = db.session.execute(select(CaseMembership).where(
        CaseMembership.case_id == evidence.case_id, CaseMembership.user_id == target_id,
        CaseMembership.is_active.is_(True))).scalar_one_or_none()
    if target is None or not target.is_active or membership is None or \
            "evidence:transfer" not in case_service.CASE_CAPABILITIES[membership.role]:
        raise ConflictError("The recipient must be an active case member able to hold custody.",
                            code="invalid_recipient")
    transfer = EvidenceTransfer(
        evidence_id=evidence.id, case_id=evidence.case_id, from_user_id=from_id, to_user_id=target_id,
        initiated_by=user.id, kind=kind, reason=reason,
        expires_at=utcnow() + timedelta(days=current_app.config["TRANSFER_TTL_DAYS"]))
    db.session.add(transfer)
    db.session.flush()
    custody_service.record_event(
        evidence, user.id, "transfer_requested", transfer_id=transfer.id,
        previous_state=custody_service.evidence_state(evidence),
        new_state={"pending_custodian_id": str(target_id), "kind": kind}, hash_info={"sha256": evidence.sha256},
        verification={"reason": reason})
    audit_service.record("transfer.requested", category="custody", actor_id=user.id, resource_type="transfer",
                         resource_id=transfer.id, case_id=evidence.case_id,
                         details={"evidence_id": str(evidence.id), "from": str(from_id), "to": str(target_id),
                                  "kind": kind})
    db.session.commit()
    return transfer


def _load_for_response(transfer_id) -> tuple[EvidenceTransfer, Evidence]:
    preview = db.session.get(EvidenceTransfer, transfer_id)
    if preview is None:
        raise NotFoundError("Transfer not found.")
    evidence = custody_service.lock_evidence(preview.evidence_id)
    transfer = db.session.execute(select(EvidenceTransfer).where(EvidenceTransfer.id == transfer_id)
                                  .with_for_update(of=EvidenceTransfer)
                                  .execution_options(populate_existing=True)).scalar_one()
    return transfer, evidence


def respond(user: User, transfer_id, *, accept: bool, note: str | None) -> EvidenceTransfer:
    transfer, evidence = _load_for_response(transfer_id)
    if user.id != transfer.responder_id:
        raise NotFoundError("Transfer not found.")
    if transfer.status != "pending":
        raise ConflictError(f"The transfer is already {transfer.status}.", code="transfer_not_pending")
    now = utcnow()
    if transfer.expires_at <= now:
        transfer.status, transfer.responded_at = "expired", now
        custody_service.record_event(evidence, user.id, "transfer_cancelled", transfer_id=transfer.id,
                                     verification={"reason": "expired"}, hash_info={"sha256": evidence.sha256})
        db.session.commit()
        raise ConflictError("The transfer has expired.", code="transfer_expired")
    previous = custody_service.evidence_state(evidence)
    transfer.responded_by, transfer.responded_at, transfer.response_note = user.id, now, note
    if accept:
        if evidence.current_custodian_id != transfer.from_user_id:
            transfer.status = "cancelled"
            db.session.commit()
            raise ConflictError("Custody changed since the request was created.", code="custody_changed")
        membership_ok = db.session.execute(select(CaseMembership.id).where(
            CaseMembership.case_id == evidence.case_id, CaseMembership.user_id == transfer.to_user_id,
            CaseMembership.is_active.is_(True))).scalar_one_or_none()
        if not membership_ok:
            transfer.status = "cancelled"
            db.session.commit()
            raise ConflictError("The recipient is no longer a member of the case.", code="invalid_recipient")
        transfer.status = "accepted"
        evidence.current_custodian_id = transfer.to_user_id
    else:
        transfer.status = "rejected"
    custody_service.record_event(
        evidence, user.id, "transfer_accepted" if accept else "transfer_rejected", transfer_id=transfer.id,
        previous_state=previous, new_state=custody_service.evidence_state(evidence),
        hash_info={"sha256": evidence.sha256},
        verification={"from_user_id": str(transfer.from_user_id), "to_user_id": str(transfer.to_user_id),
                      "note": note})
    audit_service.record("transfer.accepted" if accept else "transfer.rejected", category="custody",
                         actor_id=user.id, resource_type="transfer", resource_id=transfer.id,
                         case_id=evidence.case_id, details={"evidence_id": str(evidence.id)})
    db.session.commit()
    return transfer


def cancel(user: User, transfer_id) -> EvidenceTransfer:
    transfer, evidence = _load_for_response(transfer_id)
    if user.id != transfer.initiated_by:
        raise NotFoundError("Transfer not found.")
    if transfer.status != "pending":
        raise ConflictError(f"The transfer is already {transfer.status}.", code="transfer_not_pending")
    transfer.status, transfer.responded_at, transfer.responded_by = "cancelled", utcnow(), user.id
    custody_service.record_event(evidence, user.id, "transfer_cancelled", transfer_id=transfer.id,
                                 hash_info={"sha256": evidence.sha256}, verification={"reason": "cancelled_by_initiator"})
    audit_service.record("transfer.cancelled", category="custody", actor_id=user.id, resource_type="transfer",
                         resource_id=transfer.id, case_id=evidence.case_id)
    db.session.commit()
    return transfer


def evidence_transfers_query(user: User, evidence_id):
    evidence = db.session.get(Evidence, evidence_id)
    if evidence is None:
        raise NotFoundError("Evidence not found.")
    case_service.authorize_case(user, evidence.case_id, "custody:read")
    return EvidenceTransfer.query.filter(EvidenceTransfer.evidence_id == evidence_id).order_by(
        EvidenceTransfer.created_at.desc())


def my_transfers_query(user: User, *, direction: str, status: str | None):
    query = EvidenceTransfer.query
    incoming = ((EvidenceTransfer.kind == "push") & (EvidenceTransfer.to_user_id == user.id)) | \
               ((EvidenceTransfer.kind == "pull") & (EvidenceTransfer.from_user_id == user.id))
    outgoing = EvidenceTransfer.initiated_by == user.id
    if direction == "incoming":
        query = query.filter(incoming)
    elif direction == "outgoing":
        query = query.filter(outgoing)
    else:
        query = query.filter(incoming | outgoing)
    if status:
        query = query.filter(EvidenceTransfer.status == status)
    return query.order_by(EvidenceTransfer.created_at.desc())
