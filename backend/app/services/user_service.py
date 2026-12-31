"""User profile and administrative account management."""
from __future__ import annotations

from sqlalchemy import or_, select

from ..errors import ConflictError, NotFoundError, PermissionDenied
from ..extensions import db
from ..models import Role, User
from ..models.permission import Permission
from ..utils.responses import apply_sort, like_pattern
from ..utils.security import utcnow
from . import audit_service
from .auth_service import revoke_user_sessions


def get_user(user_id) -> User:
    user = db.session.get(User, user_id)
    if user is None:
        raise NotFoundError("User not found.")
    return user


def update_profile(user: User, data: dict) -> User:
    if "full_name" in data and data["full_name"] != user.full_name:
        user.full_name = data["full_name"]
        audit_service.record("user.profile_updated", category="user", actor_id=user.id, resource_type="user",
                             resource_id=user.id, details={"fields": ["full_name"]})
    db.session.commit()
    return user


def list_users_query(*, role=None, is_active=None, q=None):
    query = User.query.join(Role, Role.id == User.role_id)
    if role:
        query = query.filter(Role.name == role)
    if is_active is not None:
        query = query.filter(User.is_active.is_(is_active))
    if q:
        pattern = like_pattern(q)
        query = query.filter(or_(User.email.ilike(pattern, escape="\\"), User.full_name.ilike(pattern, escape="\\")))
    return apply_sort(query, {"created_at": User.created_at, "email": User.email, "full_name": User.full_name,
                              "last_login_at": User.last_login_at}, "-created_at")


def set_active(actor: User, user_id, active: bool, reason: str | None) -> User:
    user = db.session.execute(select(User).where(User.id == user_id).with_for_update(of=User)).scalar_one_or_none()
    if user is None:
        raise NotFoundError("User not found.")
    if user.id == actor.id:
        raise PermissionDenied("You cannot change the status of your own account.", code="self_modification")
    if active and not user.email_verified:
        raise ConflictError("The user has not verified their email address.", code="email_not_verified")
    if user.is_active != active:
        user.is_active = active
        user.deactivated_at = None if active else utcnow()
        revoked = 0 if active else revoke_user_sessions(user.id, reason="account_deactivated")
        audit_service.record("user.activated" if active else "user.deactivated", category="user",
                             actor_id=actor.id, resource_type="user", resource_id=user.id,
                             details={"reason": reason, "sessions_revoked": revoked})
    db.session.commit()
    return user


def change_role(actor: User, user_id, role_name: str) -> User:
    user = db.session.execute(select(User).where(User.id == user_id).with_for_update(of=User)).scalar_one_or_none()
    if user is None:
        raise NotFoundError("User not found.")
    if user.id == actor.id:
        raise PermissionDenied("You cannot change your own role.", code="self_modification")
    role = db.session.execute(select(Role).where(Role.name == role_name)).scalar_one_or_none()
    if role is None:
        raise NotFoundError("Role not found.")
    previous = user.role.name
    if previous != role.name:
        user.role_id = role.id
        revoke_user_sessions(user.id, reason="role_changed")
        audit_service.record("user.role_changed", category="user", actor_id=actor.id, resource_type="user",
                             resource_id=user.id, details={"from": previous, "to": role.name})
    db.session.commit()
    return user


def list_roles() -> list[Role]:
    return Role.query.order_by(Role.name).all()


def list_permissions() -> list[Permission]:
    return Permission.query.order_by(Permission.code).all()
