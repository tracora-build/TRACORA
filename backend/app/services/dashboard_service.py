"""Permission-aware dashboard aggregates.

Scopes
------
* Case/evidence *lists* are limited to cases the user is a member of (or all cases for
  ``cases:read_all`` holders).
* Aggregate *counts* are organisation-wide only for ``dashboard:global`` / ``cases:read_all`` holders.
* Audit-derived panels show only the user's own activity unless they hold ``audit:read``.
"""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func, select

from ..extensions import db
from ..models import AuditLog, Case, CaseInvitation, CaseMembership, Evidence, EvidenceTransfer, User
from ..utils.security import utcnow


def _member_case_ids(user: User):
    return select(CaseMembership.case_id).where(CaseMembership.user_id == user.id, CaseMembership.is_active.is_(True))


def _counts(rows) -> dict:
    return {key: count for key, count in rows}


def build_dashboard(user: User) -> dict:
    sees_all_cases = user.has_permission("cases:read_all")
    org_counts = sees_all_cases or user.has_permission("dashboard:global")
    member_ids = _member_case_ids(user)

    case_filter = [] if org_counts else [Case.id.in_(member_ids)]
    evidence_filter = [] if org_counts else [Evidence.case_id.in_(member_ids)]
    list_case_filter = [] if sees_all_cases else [Case.id.in_(member_ids)]

    cases_by_status = _counts(db.session.execute(
        select(Case.status, func.count()).where(*case_filter).group_by(Case.status)).all())
    cases_by_priority = _counts(db.session.execute(
        select(Case.priority, func.count()).where(*case_filter).group_by(Case.priority)).all())
    evidence_by_status = _counts(db.session.execute(
        select(Evidence.status, func.count()).where(*evidence_filter).group_by(Evidence.status)).all())
    total_size = db.session.execute(select(func.coalesce(func.sum(Evidence.size_bytes), 0)).where(*evidence_filter)).scalar()
    derivatives = db.session.execute(select(func.count()).select_from(Evidence).where(
        *evidence_filter, Evidence.parent_id.isnot(None))).scalar()
    in_my_custody = db.session.execute(select(func.count()).select_from(Evidence).where(
        Evidence.current_custodian_id == user.id)).scalar()

    since = utcnow() - timedelta(days=30)
    audit_scope = [] if user.has_permission("audit:read") else [AuditLog.actor_id == user.id]
    by_day = db.session.execute(
        select(func.date_trunc("day", AuditLog.created_at).label("d"), func.count())
        .where(AuditLog.created_at >= since, AuditLog.category != "security", *audit_scope)
        .group_by("d").order_by("d")).all()
    top_actors = []
    if org_counts or user.has_permission("audit:read"):
        top_actors = [{"user_id": str(uid), "full_name": name, "events": count} for uid, name, count in db.session.execute(
            select(AuditLog.actor_id, User.full_name, func.count().label("c"))
            .join(User, User.id == AuditLog.actor_id).where(AuditLog.created_at >= since)
            .group_by(AuditLog.actor_id, User.full_name).order_by(func.count().desc()).limit(5)).all()]

    recent_filter = [AuditLog.category != "security"]
    if not sees_all_cases:
        recent_filter.append((AuditLog.actor_id == user.id) | AuditLog.case_id.in_(member_ids))
    recent = db.session.execute(select(AuditLog).where(*recent_filter).order_by(AuditLog.id.desc()).limit(15)).scalars().all()

    summaries = []
    for case in db.session.execute(select(Case).where(*list_case_filter).order_by(Case.updated_at.desc()).limit(5)).scalars():
        summaries.append({
            "case_id": str(case.id), "case_number": case.case_number, "title": case.title, "status": case.status,
            "priority": case.priority,
            "evidence_count": db.session.execute(select(func.count()).select_from(Evidence).where(
                Evidence.case_id == case.id)).scalar(),
            "pending_transfers": db.session.execute(select(func.count()).select_from(EvidenceTransfer).where(
                EvidenceTransfer.case_id == case.id, EvidenceTransfer.status == "pending")).scalar(),
            "updated_at": case.updated_at.isoformat(),
        })

    if user.has_permission("audit:read"):
        security_filter = [AuditLog.category.in_(("security", "authentication")), AuditLog.outcome != "success"]
    else:
        security_filter = [AuditLog.category.in_(("security", "authentication")), AuditLog.actor_id == user.id]
    security = db.session.execute(select(AuditLog).where(*security_filter).order_by(AuditLog.id.desc()).limit(10)).scalars().all()

    pending_invitations = db.session.execute(select(func.count()).select_from(CaseInvitation).where(
        CaseInvitation.invitee_id == user.id, CaseInvitation.status == "pending")).scalar()
    awaiting_response = db.session.execute(select(func.count()).select_from(EvidenceTransfer).where(
        EvidenceTransfer.status == "pending",
        ((EvidenceTransfer.kind == "push") & (EvidenceTransfer.to_user_id == user.id)) |
        ((EvidenceTransfer.kind == "pull") & (EvidenceTransfer.from_user_id == user.id)))).scalar()

    def brief(entry: AuditLog) -> dict:
        return {"id": entry.id, "event_type": entry.event_type, "category": entry.category, "outcome": entry.outcome,
                "actor_id": str(entry.actor_id) if entry.actor_id else None, "case_id": str(entry.case_id) if entry.case_id else None,
                "timestamp": entry.created_at.isoformat()}

    return {
        "scope": "organisation" if org_counts else "member_cases",
        "cases": {"total": sum(cases_by_status.values()), "by_status": cases_by_status, "by_priority": cases_by_priority},
        "evidence": {"total": sum(evidence_by_status.values()), "by_status": evidence_by_status,
                     "total_size_bytes": int(total_size), "derivatives": derivatives, "in_my_custody": in_my_custody},
        "investigator_activity": {"last_30_days": [{"day": d.date().isoformat(), "events": c} for d, c in by_day],
                                  "top_actors": top_actors},
        "recent_activities": [brief(e) for e in recent],
        "investigation_summaries": summaries,
        "security_events": [brief(e) for e in security],
        "pending": {"case_invitations": pending_invitations, "transfers_awaiting_my_response": awaiting_response},
    }
