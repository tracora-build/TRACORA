from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity

from app.services.investigator_service import InvestigatorService

investigator_bp = Blueprint(
    "investigator",
    __name__,
    url_prefix="/api/investigators"
)


@investigator_bp.route("/search", methods=["GET"])
@jwt_required()
def search_investigators():
    search_term = request.args.get("q", "")

    try:
        investigators = InvestigatorService.search_investigators(
            search_term
        )

        return jsonify({
            "status": "success",
            "investigators": investigators
        }), 200

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Unable to search investigators."
        }), 500


@investigator_bp.route("/<int:user_id>", methods=["GET"])
@jwt_required()
def get_investigator(user_id):
    try:
        investigator = InvestigatorService.get_investigator(user_id)

        if not investigator:
            return jsonify({
                "status": "error",
                "message": "Investigator not found."
            }), 404

        return jsonify({
            "status": "success",
            "investigator": investigator
        }), 200

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Unable to retrieve investigator."
        }), 500


@investigator_bp.route("/deactivate", methods=["POST"])
@jwt_required()
def deactivate_investigator():
    requesting_user_id = int(get_jwt_identity())

    try:
        success = InvestigatorService.deactivate_investigator(
            requesting_user_id,
            requesting_user_id
        )

        if not success:
            return jsonify({
                "status": "error",
                "message": "Investigator not found."
            }), 404

        return jsonify({
            "status": "success",
            "message": "Your account has been deactivated."
        }), 200

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Unable to deactivate account."
        }), 500