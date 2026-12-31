"""User and role administration (/api/v1/users, /roles, /permissions)."""
from __future__ import annotations

from flask import Blueprint

from ..models.role import DEFAULT_ROLES
from ..services import user_service
from ..utils.auth import auth_required, current_user
from ..utils.responses import paginate, success
from ..utils.validation import F, json_body, query_args

bp = Blueprint("users", __name__)


@bp.get("/users/me")
@auth_required()
def me():
    return success(current_user().to_dict(include_private=True))


@bp.patch("/users/me")
@auth_required()
def update_me():
    data = json_body({"full_name": F(min_len=2, max_len=200)}, partial=True)
    return success(user_service.update_profile(current_user(), data).to_dict(include_private=True), "Profile updated.")


@bp.get("/users")
@auth_required("users:read")
def list_users():
    args = query_args({"role": F(choices=tuple(DEFAULT_ROLES)), "is_active": F("bool"), "q": F(max_len=100)})
    query = user_service.list_users_query(role=args.get("role"), is_active=args.get("is_active"), q=args.get("q"))
    return success(paginate(query, lambda u: u.to_dict()))


@bp.get("/users/<uuid:user_id>")
@auth_required("users:read")
def get_user(user_id):
    return success(user_service.get_user(user_id).to_dict())


@bp.patch("/users/<uuid:user_id>/status")
@auth_required("users:manage")
def set_status(user_id):
    data = json_body({"is_active": F("bool", required=True), "reason": F(max_len=500)})
    user = user_service.set_active(current_user(), user_id, data["is_active"], data.get("reason"))
    return success(user.to_dict(), "Account activated." if user.is_active else "Account deactivated.")


@bp.patch("/users/<uuid:user_id>/role")
@auth_required("users:manage", step_up=True)
def set_role(user_id):
    data = json_body({"role": F(required=True, choices=tuple(DEFAULT_ROLES))})
    return success(user_service.change_role(current_user(), user_id, data["role"]).to_dict(), "Role updated.")


@bp.get("/roles")
@auth_required("users:read")
def roles():
    return success({"items": [r.to_dict() for r in user_service.list_roles()]})


@bp.get("/permissions")
@auth_required("users:read")
def permissions():
    return success({"items": [p.to_dict() for p in user_service.list_permissions()]})
