"""Case management: lifecycle, memberships, invitations and case-level authorisation.

Authorisation model (deny by default):
* A user may touch a case only through an *active membership* whose role grants the capability,
  or - read only - through the global ``cases:read_all`` permission (supervisors / auditors).
* Non-members receive ``404`` (not ``403``) so case identifiers cannot be enumerated (IDOR defence).
"""
from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import timedelta

from flask import current_app
from sqlalchemy import func, or_, select

from ..errors import ConflictError, NotFoundError, PermissionDenied, ValidationError
from ..extensions import db
from ..models import Case, CaseInvitation, CaseMembership, Evidence, EvidenceTransfer, User
from ..utils.responses import apply_sort, like_pattern
from ..utils.security import utcnow
from . import audit_service

_READ = {"case:read", "evidence:read", "custody:read"}
CASE_CAPABILITIES: dict[str, set[str]] = {
    "lead": _READ | {"case:update", "case:close", "case:archive", "case:members", "case:invite",
                     "evidence:upload", "evidence:download", "evidence:verify", "evidence:status",
                     "evidence:update", "evidence:transfer", "evidence:archive", "report:generate"},
    "investigator": _READ | {"evidence:upload", "evidence:download", "evidence:verify", "evidence:update",
                             "evidence:transfer", "report:generate"},
    "reviewer": _READ | {"evidence:download", "evidence:verify", "report:generate"},
    "observer": set(_READ),
}
GLOBAL_READ_CAPABILITIES = _READ | {"report:generate"}
# Capabilities that modify the investigation: refused once the case is closed/archived.
WRITE_CAPABILITIES = {"case:update", "case:members", "case:invite", "evidence:upload", "evidence:status",
                      "evidence:update", "evidence:transfer", "evidence:archive"}


@dataclass
class CaseAccess:
    case: Case
    membership: CaseMembership | None
    capabilities: set[str]

    @property
    def role(self) -> str | None:
        return self.membership.role if self.membership else None


def _membership(case_id, user_id) -> CaseMembership | None:
    return db.session.execute(
        select(CaseMembership).where(CaseMembership.case_id == case_id, CaseMembership.user_id == user_id,
                                     CaseMembership.is_active.is_(True))
    ).scalar_one_or_none()


def authorize_case(user: User, case_id, capability: str, *, lock: bool = False) -> CaseAccess:
    if lock:
        case = db.session.execute(select(Case).where(Case.id == case_id).with_for_update(of=Case)).scalar_one_or_none()
    else:
        case = db.session.get(Case, case_id)
    membership = _membership(case_id, user.id) if case else None
    caps: set[str] = set(CASE_CAPABILITIES[membership.role]) if membership else set()
    if user.has_permission("cases:read_all"):
        caps |= GLOBAL_READ_CAPABILITIES
    if case is None or not caps:
        if case is not None:  # existing case, unrelated user: record probable IDOR attempt
            audit_service.record("authz.case_access_denied", category="security", outcome="denied",
                                 actor_id=user.id, case_id=case.id, details={"capability": capability},
                                 commit=True)
        raise NotFoundError("Case not found.")
    if capability not in caps:
        audit_service.record("authz.capability_denied", category="security", outcome="denied", actor_id=user.id,
                             case_id=case.id, details={"capability": capability, "role": membership.role if membership else None},
                             commit=True)
        raise PermissionDenied()
    if capability in WRITE_CAPABILITIES and not case.is_writable:
        raise ConflictError("The case is closed or archived and can no longer be modified.", code="case_not_writable")
    return CaseAccess(case, membership, caps)


def case_payload(access: CaseAccess) -> dict:
    data = access.case.to_dict()
    data["my_role"] = access.role
    data["my_capabilities"] = sorted(access.capabilities)
    return data


def _new_case_number() -> str:
    return f"TRC-{utcnow().year}-{secrets.token_hex(4).upper()}"


# ------------------------------------------------------------------ lifecycle
def create_case(user: User, data: dict) -> CaseAccess:
    case = Case(case_number=_new_case_number(), title=data["title"], description=data.get("description", ""),
                priority=data.get("priority", "medium"), created_by=user.id)
    db.session.add(case)
    db.session.flush()
    membership = CaseMembership(case_id=case.id, user_id=user.id, role="lead", added_by=user.id)
    db.session.add(membership)
    audit_service.record("case.created", category="case", actor_id=user.id, resource_type="case",
                         resource_id=case.id, case_id=case.id, details={"case_number": case.case_number})
    db.session.commit()
    return CaseAccess(case, membership, set(CASE_CAPABILITIES["lead"]))


def update_case(user: User, case_id, data: dict) -> CaseAccess:
    access = authorize_case(user, case_id, "case:update", lock=True)
    changes = {}
    for key, value in data.items():
        if getattr(access.case, key) != value:
            changes[key] = {"from": getattr(access.case, key), "to": value}
            setattr(access.case, key, value)
    if changes:
        audit_service.record("case.updated", category="case", actor_id=user.id, resource_type="case",
                             resource_id=case_id, case_id=case_id, details={"fields": sorted(changes)})
    db.session.commit()
    return access


def list_cases_query(user: User, *, scope: str, status=None, priority=None, q=None):
    query = Case.query
    if scope == "all":
        if not user.has_permission("cases:read_all"):
            raise PermissionDenied()
    else:
        query = query.join(CaseMembership, CaseMembership.case_id == Case.id).filter(
            CaseMembership.user_id == user.id, CaseMembership.is_active.is_(True))
    if status:
        query = query.filter(Case.status == status)
    if priority:
        query = query.filter(Case.priority == priority)
    if q:
        pattern = like_pattern(q)
        query = query.filter(or_(Case.title.ilike(pattern, escape="\\"), Case.case_number.ilike(pattern, escape="\\")))
    return apply_sort(query, {"created_at": Case.created_at, "updated_at": Case.updated_at, "title": Case.title,
                              "priority": Case.priority, "status": Case.status, "case_number": Case.case_number},
                      "-created_at")


def close_case(user: User, case_id, reason: str) -> CaseAccess:
    access = authorize_case(user, case_id, "case:close", lock=True)
    case = access.case
    if case.status not in ("open", "under_review"):
        raise ConflictError("Only open cases can be closed.", code="invalid_case_state")
    pending = db.session.execute(
        select(func.count(EvidenceTransfer.id)).where(EvidenceTransfer.case_id == case.id,
                                                      EvidenceTransfer.status == "pending")).scalar()
    if pending:
        raise ConflictError("Resolve pending evidence transfers before closing the case.",
                            code="pending_transfers", details={"pending_transfers": pending})
    now = utcnow()
    case.status, case.closed_at, case.closed_by, case.close_reason = "closed", now, user.id, reason
    for invitation in db.session.execute(select(CaseInvitation).where(
            CaseInvitation.case_id == case.id, CaseInvitation.status == "pending")).scalars():
        invitation.status, invitation.responded_at = "revoked", now
    audit_service.record("case.closed", category="case", actor_id=user.id, resource_type="case",
                         resource_id=case.id, case_id=case.id, details={"reason": reason})
    db.session.commit()
    return access


def archive_case(user: User, case_id) -> CaseAccess:
    access = authorize_case(user, case_id, "case:archive", lock=True)
    if access.case.status != "closed":
        raise ConflictError("Only closed cases can be archived.", code="invalid_case_state")
    access.case.status, access.case.archived_at = "archived", utcnow()
    audit_service.record("case.archived", category="case", actor_id=user.id, resource_type="case",
                         resource_id=case_id, case_id=case_id)
    db.session.commit()
    return access


# ------------------------------------------------------------------ memberships
def _lead_count(case_id) -> int:
    return db.session.execute(select(func.count(CaseMembership.id)).where(
        CaseMembership.case_id == case_id, CaseMembership.role == "lead",
        CaseMembership.is_active.is_(True))).scalar()


def _add_membership(case: Case, user_id, role: str, added_by) -> CaseMembership:
    existing = db.session.execute(select(CaseMembership).where(
        CaseMembership.case_id == case.id, CaseMembership.user_id == user_id).with_for_update(of=CaseMembership)).scalar_one_or_none()
    if existing and existing.is_active:
        raise ConflictError("The user is already a member of this case.", code="already_member")
    if existing:
        existing.is_active, existing.role, existing.removed_at, existing.added_by = True, role, None, added_by
        existing.joined_at = utcnow()
        return existing
    membership = CaseMembership(case_id=case.id, user_id=user_id, role=role, added_by=added_by)
    db.session.add(membership)
    db.session.flush()
    return membership


def list_members(user: User, case_id) -> list[CaseMembership]:
    authorize_case(user, case_id, "case:read")
    return db.session.execute(select(CaseMembership).where(
        CaseMembership.case_id == case_id, CaseMembership.is_active.is_(True)).order_by(CaseMembership.joined_at)
    ).scalars().all()


def change_member_role(user: User, case_id, member_user_id, role: str) -> CaseMembership:
    authorize_case(user, case_id, "case:members", lock=True)
    member = _membership(case_id, member_user_id)
    if member is None:
        raise NotFoundError("Member not found.")
    if member.role == "lead" and role != "lead" and _lead_count(case_id) <= 1:
        raise ConflictError("A case must keep at least one lead.", code="last_lead")
    previous, member.role = member.role, role
    audit_service.record("case.member_role_changed", category="case", actor_id=user.id, resource_type="case",
                         resource_id=case_id, case_id=case_id,
                         details={"user_id": str(member_user_id), "from": previous, "to": role})
    db.session.commit()
    return member


def remove_member(user: User, case_id, member_user_id) -> None:
    if user.id == member_user_id:
        authorize_case(user, case_id, "case:read", lock=True)  # members may always leave a case
    else:
        authorize_case(user, case_id, "case:members", lock=True)
    member = _membership(case_id, member_user_id)
    if member is None:
        raise NotFoundError("Member not found.")
    if member.role == "lead" and _lead_count(case_id) <= 1:
        raise ConflictError("A case must keep at least one lead.", code="last_lead")
    holding = db.session.execute(select(func.count(Evidence.id)).where(
        Evidence.case_id == case_id, Evidence.current_custodian_id == member_user_id)).scalar()
    if holding:
        raise ConflictError("The member still holds custody of evidence; transfer it first.",
                            code="member_holds_evidence", details={"evidence_count": holding})
    member.is_active, member.removed_at = False, utcnow()
    audit_service.record("case.member_removed", category="case", actor_id=user.id, resource_type="case",
                         resource_id=case_id, case_id=case_id, details={"user_id": str(member_user_id)})
    db.session.commit()


def assign_investigator(actor: User, case_id, target_user_id, role: str) -> CaseMembership:
    """Direct assignment by a supervisor (global ``cases:assign``), bypassing the invitation flow."""
    if not actor.has_permission("cases:assign"):
        raise PermissionDenied()
    case = db.session.execute(select(Case).where(Case.id == case_id).with_for_update(of=Case)).scalar_one_or_none()
    if case is None:
        raise NotFoundError("Case not found.")
    if not case.is_writable:
        raise ConflictError("The case is closed or archived.", code="case_not_writable")
    target = db.session.get(User, target_user_id)
    if target is None or not target.is_active:
        raise NotFoundError("User not found.")
    membership = _add_membership(case, target.id, role, actor.id)
    audit_service.record("case.investigator_assigned", category="case", actor_id=actor.id, resource_type="case",
                         resource_id=case.id, case_id=case.id, details={"user_id": str(target.id), "role": role})
    db.session.commit()
    return membership


# ------------------------------------------------------------------ invitations
def create_invitation(user: User, case_id, invitee_id, role: str, message: str | None) -> CaseInvitation:
    access = authorize_case(user, case_id, "case:invite", lock=True)
    invitee = db.session.get(User, invitee_id)
    if invitee is None or not invitee.is_active or not invitee.email_verified:
        raise NotFoundError("Invitee not found.")
    if _membership(case_id, invitee.id):
        raise ConflictError("The user is already a member of this case.", code="already_member")
    pending = db.session.execute(select(CaseInvitation).where(
        CaseInvitation.case_id == case_id, CaseInvitation.invitee_id == invitee.id,
        CaseInvitation.status == "pending")).scalar_one_or_none()
    if pending and pending.expires_at > utcnow():
        raise ConflictError("A pending invitation already exists.", code="invitation_exists")
    if pending:
        pending.status = "expired"
        db.session.flush()
    invitation = CaseInvitation(case_id=case_id, invitee_id=invitee.id, invited_by=user.id, role=role,
                                message=message,
                                expires_at=utcnow() + timedelta(days=current_app.config["INVITATION_TTL_DAYS"]))
    db.session.add(invitation)
    db.session.flush()
    audit_service.record("case.invitation_created", category="case", actor_id=user.id,
                         resource_type="invitation", resource_id=invitation.id, case_id=case_id,
                         details={"invitee_id": str(invitee.id), "role": role})
    db.session.commit()
    del access
    return invitation


def _load_invitation(invitation_id) -> CaseInvitation:
    invitation = db.session.execute(select(CaseInvitation).where(CaseInvitation.id == invitation_id)
                                    .with_for_update(of=CaseInvitation)).scalar_one_or_none()
    if invitation is None:
        raise NotFoundError("Invitation not found.")
    return invitation


def respond_to_invitation(user: User, invitation_id, accept: bool) -> CaseInvitation:
    invitation = _load_invitation(invitation_id)
    if invitation.invitee_id != user.id:
        raise NotFoundError("Invitation not found.")
    if invitation.status != "pending":
        raise ConflictError(f"The invitation is already {invitation.status}.", code="invitation_not_pending")
    now = utcnow()
    if invitation.expires_at <= now:
        invitation.status, invitation.responded_at = "expired", now
        db.session.commit()
        raise ConflictError("The invitation has expired.", code="invitation_expired")
    if accept:
        case = db.session.execute(select(Case).where(Case.id == invitation.case_id).with_for_update(of=Case)).scalar_one()
        if not case.is_writable:
            raise ConflictError("The case is closed or archived.", code="case_not_writable")
        _add_membership(case, user.id, invitation.role, invitation.invited_by)
    invitation.status = "accepted" if accept else "rejected"
    invitation.responded_at = now
    audit_service.record("case.invitation_accepted" if accept else "case.invitation_rejected", category="case",
                         actor_id=user.id, resource_type="invitation", resource_id=invitation.id,
                         case_id=invitation.case_id, details={"role": invitation.role})
    db.session.commit()
    return invitation


def revoke_invitation(user: User, case_id, invitation_id) -> CaseInvitation:
    authorize_case(user, case_id, "case:invite", lock=True)
    invitation = _load_invitation(invitation_id)
    if invitation.case_id != case_id:
        raise NotFoundError("Invitation not found.")
    if invitation.status != "pending":
        raise ConflictError(f"The invitation is already {invitation.status}.", code="invitation_not_pending")
    invitation.status, invitation.responded_at = "revoked", utcnow()
    audit_service.record("case.invitation_revoked", category="case", actor_id=user.id, resource_type="invitation",
                         resource_id=invitation.id, case_id=case_id)
    db.session.commit()
    return invitation


def case_invitations_query(user: User, case_id, status: str | None):
    authorize_case(user, case_id, "case:invite")
    query = CaseInvitation.query.filter(CaseInvitation.case_id == case_id)
    return query.filter(CaseInvitation.status == status) if status else query


def my_invitations_query(user: User, status: str | None):
    query = CaseInvitation.query.filter(CaseInvitation.invitee_id == user.id)
    return query.filter(CaseInvitation.status == status) if status else query


def case_activity_query(user: User, case_id):
    authorize_case(user, case_id, "case:read")
    return audit_service.query_entries(case_id=case_id).filter(
        audit_service.AuditLog.category != "security")


def validate_role(role: str) -> str:
    if role not in CASE_CAPABILITIES:
        raise ValidationError(details={"role": "Invalid case role."})
    return role
