from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity

from app.services.case_invitation_service import CaseInvitationService


case_invitation_bp = Blueprint(
    "case_invitation",
    __name__,
    url_prefix="/api/cases"
)


def get_current_user_id():
    return int(get_jwt_identity())


@case_invitation_bp.route("/<int:case_id>/invite", methods=["POST"])
@jwt_required()
def invite_investigator(case_id):
    data = request.get_json(silent=True) or {}

    invited_user_id = data.get("user_id")

    if not invited_user_id:
        return jsonify({
            "status": "error",
            "message": "user_id is required."
        }), 400

    try:
        invited_user_id = int(invited_user_id)

        invitation = CaseInvitationService.invite_investigator(
            case_id=case_id,
            invited_user_id=invited_user_id,
            requesting_user_id=get_current_user_id()
        )

        return jsonify({
            "status": "success",
            "message": "Case invitation sent successfully.",
            "invitation": {
                "membership_id": invitation.membership_id,
                "case_id": invitation.case_id,
                "user_id": invitation.user_id,
                "role": invitation.role,
                "invitation_status": invitation.invitation_status
            }
        }), 201

    except (ValueError, TypeError):
        return jsonify({
            "status": "error",
            "message": "Invalid user_id or invitation request."
        }), 400

    except PermissionError as error:
        return jsonify({
            "status": "error",
            "message": str(error)
        }), 403

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Unable to send invitation."
        }), 500


@case_invitation_bp.route("/invitations/pending", methods=["GET"])
@jwt_required()
def get_pending_invitations():
    try:
        invitations = CaseInvitationService.get_pending_invitations(
            get_current_user_id()
        )

        return jsonify({
            "status": "success",
            "count": len(invitations),
            "invitations": [
                {
                    "membership_id": invitation.membership_id,
                    "case_id": invitation.case_id,
                    "role": invitation.role,
                    "invitation_status": invitation.invitation_status,
                    "joined_at": (
                        invitation.joined_at.isoformat()
                        if invitation.joined_at else None
                    )
                }
                for invitation in invitations
            ]
        }), 200

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Unable to retrieve invitations."
        }), 500


@case_invitation_bp.route(
    "/invitations/<int:membership_id>/respond",
    methods=["POST"]
)
@jwt_required()
def respond_to_invitation(membership_id):
    data = request.get_json(silent=True) or {}

    response = data.get("response", "").upper()

    if response not in ("ACCEPTED", "REJECTED"):
        return jsonify({
            "status": "error",
            "message": "Response must be ACCEPTED or REJECTED."
        }), 400

    try:
        invitation = CaseInvitationService.respond_to_invitation(
            membership_id=membership_id,
            user_id=get_current_user_id(),
            response=response
        )

        return jsonify({
            "status": "success",
            "message": f"Invitation {response.lower()} successfully.",
            "invitation": {
                "membership_id": invitation.membership_id,
                "case_id": invitation.case_id,
                "invitation_status": invitation.invitation_status
            }
        }), 200

    except ValueError as error:
        return jsonify({
            "status": "error",
            "message": str(error)
        }), 404

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Unable to respond to invitation."
        }), 500