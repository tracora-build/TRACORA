"""Cases, memberships, assignments and invitations."""
from __future__ import annotations

from flask import Blueprint

from ..models.case import CASE_PRIORITIES, CASE_STATUSES
from ..models.case_invitation import INVITATION_STATUSES
from ..models.case_membership import CASE_ROLES
from ..services import case_service as svc
from ..utils.auth import auth_required, current_user
from ..utils.responses import created, paginate, success
from ..utils.validation import F, json_body, query_args

bp = Blueprint("cases", __name__)

CREATE = {"title": F(required=True, min_len=3, max_len=255), "description": F(max_len=10000),
          "priority": F(choices=CASE_PRIORITIES)}
UPDATE = {"title": F(min_len=3, max_len=255), "description": F(max_len=10000), "priority": F(choices=CASE_PRIORITIES),
          "status": F(choices=("open", "under_review"))}


@bp.post("/cases")
@auth_required("cases:create")
def create_case():
    access = svc.create_case(current_user(), json_body(CREATE))
    return created(svc.case_payload(access), "Case created.")


@bp.get("/cases")
@auth_required()
def list_cases():
    args = query_args({"status": F(choices=CASE_STATUSES), "priority": F(choices=CASE_PRIORITIES),
                       "q": F(max_len=100), "scope": F(choices=("mine", "all"))})
    query = svc.list_cases_query(current_user(), scope=args.get("scope", "mine"), status=args.get("status"),
                                 priority=args.get("priority"), q=args.get("q"))
    return success(paginate(query, lambda c: c.to_dict()))


@bp.get("/cases/<uuid:case_id>")
@auth_required()
def get_case(case_id):
    return success(svc.case_payload(svc.authorize_case(current_user(), case_id, "case:read")))


@bp.patch("/cases/<uuid:case_id>")
@auth_required()
def update_case(case_id):
    data = json_body(UPDATE, partial=True)
    return success(svc.case_payload(svc.update_case(current_user(), case_id, data)), "Case updated.")


@bp.post("/cases/<uuid:case_id>/close")
@auth_required()
def close_case(case_id):
    data = json_body({"reason": F(required=True, min_len=3, max_len=2000)})
    return success(svc.case_payload(svc.close_case(current_user(), case_id, data["reason"])), "Case closed.")


@bp.post("/cases/<uuid:case_id>/archive")
@auth_required(step_up=True)
def archive_case(case_id):
    return success(svc.case_payload(svc.archive_case(current_user(), case_id)), "Case archived.")


@bp.get("/cases/<uuid:case_id>/activity")
@auth_required()
def activity(case_id):
    query = svc.case_activity_query(current_user(), case_id).order_by(svc.audit_service.AuditLog.id.desc())
    return success(paginate(query, lambda e: {k: v for k, v in e.to_dict().items()
                                              if k not in ("ip_address", "user_agent", "request_id")}))


# ---------------------------------------------------------------- members
@bp.get("/cases/<uuid:case_id>/members")
@auth_required()
def members(case_id):
    return success({"items": [m.to_dict() for m in svc.list_members(current_user(), case_id)]})


@bp.patch("/cases/<uuid:case_id>/members/<uuid:user_id>")
@auth_required()
def change_member(case_id, user_id):
    data = json_body({"role": F(required=True, choices=CASE_ROLES)})
    return success(svc.change_member_role(current_user(), case_id, user_id, data["role"]).to_dict(), "Role updated.")


@bp.delete("/cases/<uuid:case_id>/members/<uuid:user_id>")
@auth_required()
def remove_member(case_id, user_id):
    svc.remove_member(current_user(), case_id, user_id)
    return success(message="Member removed.")


@bp.post("/cases/<uuid:case_id>/assignments")
@auth_required("cases:assign")
def assign(case_id):
    data = json_body({"user_id": F("uuid", required=True), "role": F(choices=CASE_ROLES)})
    member = svc.assign_investigator(current_user(), case_id, data["user_id"], data.get("role", "investigator"))
    return created(member.to_dict(), "Investigator assigned.")


# ---------------------------------------------------------------- invitations
@bp.post("/cases/<uuid:case_id>/invitations")
@auth_required()
def invite(case_id):
    data = json_body({"user_id": F("uuid", required=True), "role": F(choices=CASE_ROLES),
                      "message": F(max_len=500, nullable=True)})
    invitation = svc.create_invitation(current_user(), case_id, data["user_id"], data.get("role", "investigator"),
                                       data.get("message"))
    return created(invitation.to_dict(), "Invitation sent.")


@bp.get("/cases/<uuid:case_id>/invitations")
@auth_required()
def case_invitations(case_id):
    args = query_args({"status": F(choices=INVITATION_STATUSES)})
    query = svc.case_invitations_query(current_user(), case_id, args.get("status")).order_by(
        svc.CaseInvitation.created_at.desc())
    return success(paginate(query, lambda i: i.to_dict()))


@bp.delete("/cases/<uuid:case_id>/invitations/<uuid:invitation_id>")
@auth_required()
def revoke_invitation(case_id, invitation_id):
    return success(svc.revoke_invitation(current_user(), case_id, invitation_id).to_dict(), "Invitation revoked.")


@bp.get("/invitations")
@auth_required()
def my_invitations():
    args = query_args({"status": F(choices=INVITATION_STATUSES)})
    query = svc.my_invitations_query(current_user(), args.get("status", "pending")).order_by(
        svc.CaseInvitation.created_at.desc())
    return success(paginate(query, lambda i: i.to_dict()))


@bp.post("/invitations/<uuid:invitation_id>/accept")
@auth_required()
def accept_invitation(invitation_id):
    return success(svc.respond_to_invitation(current_user(), invitation_id, True).to_dict(), "Invitation accepted.")


@bp.post("/invitations/<uuid:invitation_id>/reject")
@auth_required()
def reject_invitation(invitation_id):
    return success(svc.respond_to_invitation(current_user(), invitation_id, False).to_dict(), "Invitation rejected.")
