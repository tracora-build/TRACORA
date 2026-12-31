"""Investigator profiles (/api/v1/investigators/*)."""
from __future__ import annotations

from flask import Blueprint

from ..models.investigator_profile import CLEARANCE_LEVELS
from ..services import investigator_service as svc
from ..utils.auth import auth_required, current_user
from ..utils.responses import paginate, success
from ..utils.validation import F, json_body, query_args

bp = Blueprint("investigators", __name__)

SELF_SCHEMA = {
    "department": F(max_len=120, nullable=True), "specialization": F(max_len=120, nullable=True),
    "phone": F(max_len=40, nullable=True, pattern=r"^[0-9+()\-\s]*$"), "bio": F(max_len=2000, nullable=True),
    "is_available": F("bool"),
}
MANAGE_SCHEMA = {
    "badge_number": F(max_len=40, nullable=True, pattern=r"^[A-Za-z0-9\-_/]+$"),
    "clearance_level": F(choices=CLEARANCE_LEVELS),
}


@bp.get("/investigators")
@auth_required("investigators:read")
def search():
    args = query_args({"q": F(max_len=100), "department": F(max_len=120), "specialization": F(max_len=120),
                       "available": F("bool")})
    query = svc.search_query(q=args.get("q"), department=args.get("department"),
                             specialization=args.get("specialization"), available=args.get("available"))
    return success(paginate(query, lambda p: p.to_dict()))


@bp.get("/investigators/me")
@auth_required()
def my_profile():
    return success(svc.get_profile(current_user().id).to_dict())


@bp.put("/investigators/me")
@auth_required("investigators:read")
def put_my_profile():
    data = json_body(SELF_SCHEMA, partial=True)
    return success(svc.upsert_own_profile(current_user(), data).to_dict(), "Profile saved.")


@bp.get("/investigators/<uuid:user_id>")
@auth_required("investigators:read")
def get_profile(user_id):
    return success(svc.get_profile(user_id).to_dict())


@bp.patch("/investigators/<uuid:user_id>")
@auth_required("investigators:manage")
def manage_profile(user_id):
    data = json_body(MANAGE_SCHEMA, partial=True)
    return success(svc.manage_profile(current_user(), user_id, data).to_dict(), "Profile updated.")


@bp.get("/investigators/<uuid:user_id>/assignments")
@auth_required("investigators:read")
def assignments(user_id):
    return success({"items": svc.assignments(current_user(), user_id)})
