from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity

from app.services.case_service import CaseService

case_bp = Blueprint(
    "cases",
    __name__,
    url_prefix="/api/cases"
)


def serialize_case(case):
    return {
        "case_id": case.case_id,
        "case_number": case.case_number,
        "title": case.title,
        "description": case.description,
        "case_type": case.case_type,
        "status": case.status,
        "created_by": case.created_by,
        "created_at": case.created_at.isoformat()
    }


@case_bp.route("/", methods=["POST"])
@jwt_required()
def create_case():
    user_id = int(get_jwt_identity())
    data = request.get_json(silent=True) or {}

    try:
        case = CaseService.create_case(
            user_id=user_id,
            title=data.get("title"),
            description=data.get("description"),
            case_type=data.get("case_type")
        )

        return jsonify({
            "status": "success",
            "message": "Investigation case created successfully.",
            "case": serialize_case(case)
        }), 201

    except ValueError as error:
        return jsonify({
            "status": "error",
            "message": str(error)
        }), 400

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Unable to create investigation case."
        }), 500


@case_bp.route("/", methods=["GET"])
@jwt_required()
def get_user_cases():
    user_id = int(get_jwt_identity())

    try:
        cases = CaseService.get_user_cases(user_id)

        return jsonify({
            "status": "success",
            "cases": [serialize_case(case) for case in cases]
        }), 200

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Unable to retrieve cases."
        }), 500


@case_bp.route("/<int:case_id>", methods=["GET"])
@jwt_required()
def get_case(case_id):
    user_id = int(get_jwt_identity())

    try:
        case = CaseService.get_case(case_id, user_id)

        if not case:
            return jsonify({
                "status": "error",
                "message": "Case not found or access denied."
            }), 404

        return jsonify({
            "status": "success",
            "case": serialize_case(case)
        }), 200

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Unable to retrieve case."
        }), 500


@case_bp.route("/<int:case_id>", methods=["PATCH"])
@jwt_required()
def update_case(case_id):
    user_id = int(get_jwt_identity())
    data = request.get_json(silent=True) or {}

    try:
        case = CaseService.update_case(
            case_id=case_id,
            user_id=user_id,
            title=data.get("title"),
            description=data.get("description"),
            case_type=data.get("case_type")
        )

        if not case:
            return jsonify({
                "status": "error",
                "message": "Case not found."
            }), 404

        return jsonify({
            "status": "success",
            "message": "Case updated successfully.",
            "case": serialize_case(case)
        }), 200

    except PermissionError as error:
        return jsonify({
            "status": "error",
            "message": str(error)
        }), 403

    except ValueError as error:
        return jsonify({
            "status": "error",
            "message": str(error)
        }), 400

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Unable to update case."
        }), 500