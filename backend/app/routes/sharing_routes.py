from datetime import datetime

from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity

from app.services.sharing_service import SharingService


sharing_bp = Blueprint(
    "sharing",
    __name__,
    url_prefix="/api/evidence"
)


def current_user_id():
    return int(get_jwt_identity())


def parse_expiry(value):
    if not value:
        return None

    try:
        return datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )
    except (ValueError, AttributeError):
        raise ValueError("Invalid expiry date format.")


@sharing_bp.route("/<int:evidence_id>/share", methods=["POST"])
@jwt_required()
def share_evidence(evidence_id):
    try:
        data = request.get_json(silent=True) or {}

        receiver_id = data.get("shared_with_user_id")

        if not receiver_id:
            return jsonify({
                "status": "error",
                "message": "shared_with_user_id is required"
            }), 400

        share = SharingService.grant_access(
            evidence_id=evidence_id,
            owner_id=current_user_id(),
            shared_with_user_id=int(receiver_id),
            can_view=data.get("can_view", True),
            can_download=data.get("can_download", False),
            expires_at=parse_expiry(data.get("expires_at"))
        )

        return jsonify({
            "status": "success",
            "message": "Evidence access granted",
            "share_id": share.share_id
        }), 201

    except ValueError as error:
        return jsonify({
            "status": "error",
            "message": str(error)
        }), 400

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Unable to share evidence"
        }), 500


@sharing_bp.route(
    "/<int:evidence_id>/share/<int:receiver_id>",
    methods=["PATCH"]
)
@jwt_required()
def update_evidence_permission(evidence_id, receiver_id):
    try:
        data = request.get_json(silent=True) or {}

        share = SharingService.update_permission(
            evidence_id=evidence_id,
            owner_id=current_user_id(),
            shared_with_user_id=receiver_id,
            can_view=data.get("can_view"),
            can_download=data.get("can_download")
        )

        return jsonify({
            "status": "success",
            "message": "Permissions updated",
            "share_id": share.share_id
        }), 200

    except ValueError as error:
        return jsonify({
            "status": "error",
            "message": str(error)
        }), 400

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Unable to update permissions"
        }), 500


@sharing_bp.route(
    "/<int:evidence_id>/share/<int:receiver_id>",
    methods=["DELETE"]
)
@jwt_required()
def revoke_evidence_access(evidence_id, receiver_id):
    try:
        share = SharingService.revoke_access(
            evidence_id=evidence_id,
            owner_id=current_user_id(),
            shared_with_user_id=receiver_id
        )

        return jsonify({
            "status": "success",
            "message": "Evidence access revoked",
            "share_id": share.share_id
        }), 200

    except ValueError as error:
        return jsonify({
            "status": "error",
            "message": str(error)
        }), 400

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Unable to revoke access"
        }), 500