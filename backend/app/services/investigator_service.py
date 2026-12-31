"""Investigator profiles, search and case assignment overviews."""
from __future__ import annotations

from sqlalchemy import or_, select

from ..errors import ConflictError, NotFoundError, PermissionDenied
from ..extensions import db
from ..models import Case, CaseMembership, InvestigatorProfile, User
from ..utils.responses import apply_sort, like_pattern
from . import audit_service

SELF_EDITABLE = {"department", "specialization", "phone", "bio", "is_available"}
MANAGED = {"badge_number", "clearance_level"}


def get_profile(user_id) -> InvestigatorProfile:
    profile = db.session.execute(select(InvestigatorProfile).where(InvestigatorProfile.user_id == user_id)).scalar_one_or_none()
    if profile is None:
        raise NotFoundError("Investigator profile not found.")
    return profile


def upsert_own_profile(user: User, data: dict) -> InvestigatorProfile:
    profile = db.session.execute(select(InvestigatorProfile).where(InvestigatorProfile.user_id == user.id)
                                 .with_for_update()).scalar_one_or_none()
    created = profile is None
    if created:
        profile = InvestigatorProfile(user_id=user.id)
        db.session.add(profile)
    for key, value in data.items():
        setattr(profile, key, value)
    db.session.flush()
    audit_service.record("investigator.profile_created" if created else "investigator.profile_updated",
                         category="investigator", actor_id=user.id, resource_type="investigator_profile",
                         resource_id=profile.id, details={"fields": sorted(data)})
    db.session.commit()
    return profile


def manage_profile(actor: User, user_id, data: dict) -> InvestigatorProfile:
    """Privileged fields (badge number, clearance) - requires ``investigators:manage``."""
    if not actor.has_permission("investigators:manage"):
        raise PermissionDenied()
    profile = db.session.execute(select(InvestigatorProfile).where(InvestigatorProfile.user_id == user_id)
                                 .with_for_update()).scalar_one_or_none()
    if profile is None:
        target = db.session.get(User, user_id)
        if target is None:
            raise NotFoundError("User not found.")
        profile = InvestigatorProfile(user_id=user_id)
        db.session.add(profile)
    if data.get("badge_number"):
        clash = db.session.execute(select(InvestigatorProfile.id).where(
            InvestigatorProfile.badge_number == data["badge_number"],
            InvestigatorProfile.user_id != user_id)).scalar_one_or_none()
        if clash:
            raise ConflictError("The badge number is already assigned.", code="badge_number_taken")
    for key, value in data.items():
        setattr(profile, key, value)
    db.session.flush()
    audit_service.record("investigator.profile_managed", category="investigator", actor_id=actor.id,
                         resource_type="investigator_profile", resource_id=profile.id,
                         details={"user_id": str(user_id), "fields": sorted(data)})
    db.session.commit()
    return profile


def search_query(*, q=None, department=None, specialization=None, available=None):
    query = (InvestigatorProfile.query.join(User, User.id == InvestigatorProfile.user_id)
             .filter(User.is_active.is_(True)))
    if q:
        pattern = like_pattern(q)
        query = query.filter(or_(User.full_name.ilike(pattern, escape="\\"), User.email.ilike(pattern, escape="\\"),
                                 InvestigatorProfile.badge_number.ilike(pattern, escape="\\")))
    if department:
        query = query.filter(InvestigatorProfile.department.ilike(like_pattern(department), escape="\\"))
    if specialization:
        query = query.filter(InvestigatorProfile.specialization.ilike(like_pattern(specialization), escape="\\"))
    if available is not None:
        query = query.filter(InvestigatorProfile.is_available.is_(available))
    return apply_sort(query, {"full_name": User.full_name, "department": InvestigatorProfile.department,
                              "created_at": InvestigatorProfile.created_at}, "full_name")


def assignments(viewer: User, user_id) -> list[dict]:
    """Cases a user is assigned to. Own assignments, or any when holding ``cases:read_all``."""
    if viewer.id != user_id and not viewer.has_permission("cases:read_all"):
        raise PermissionDenied()
    rows = db.session.execute(
        select(CaseMembership, Case).join(Case, Case.id == CaseMembership.case_id)
        .where(CaseMembership.user_id == user_id, CaseMembership.is_active.is_(True))
        .order_by(Case.created_at.desc())).all()
    return [{"case_id": str(c.id), "case_number": c.case_number, "title": c.title, "status": c.status,
             "role": m.role, "joined_at": m.joined_at.isoformat()} for m, c in rows]
