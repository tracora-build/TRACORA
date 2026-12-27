from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity

from app.services.retention_service import RetentionService


retention_bp = Blueprint(
    "retention",
    __name__,
    url_prefix="/api/retention"
)


def current_user_id():
    return int(get_jwt_identity())


def serialize_policy(policy):
    return {
        "policy_id": policy.policy_id,
        "policy_name": policy.policy_name,
        "case_id": policy.case_id,
        "evidence_id": policy.evidence_id,
        "retention_period_days": policy.retention_period_days,
        "retain_until": (
            policy.retain_until.isoformat()
            if policy.retain_until else None
        ),
        "legal_hold": policy.legal_hold,
        "status": policy.status,
        "hold_reason": policy.hold_reason,
        "created_at": (
            policy.created_at.isoformat()
            if policy.created_at else None
        )
    }


@retention_bp.route("/policies", methods=["POST"])
@jwt_required()
def create_policy():
    try:
        data = request.get_json(silent=True) or {}

        policy = RetentionService.create_policy(
            user_id=current_user_id(),
            policy_name=data.get("policy_name"),
            retention_period_days=data.get("retention_period_days"),
            case_id=data.get("case_id"),
            evidence_id=data.get("evidence_id")
        )

        return jsonify({
            "status": "success",
            "message": "Retention policy created",
            "policy": serialize_policy(policy)
        }), 201

    except ValueError as error:
        return jsonify({
            "status": "error",
            "message": str(error)
        }), 400

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Policy creation failed"
        }), 500


@retention_bp.route("/policies", methods=["GET"])
@jwt_required()
def get_policies():
    try:
        policies = RetentionService.get_policies(
            current_user_id()
        )

        return jsonify({
            "status": "success",
            "policies": [
                serialize_policy(policy)
                for policy in policies
            ]
        }), 200

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Unable to retrieve policies"
        }), 500


@retention_bp.route(
    "/policies/<int:policy_id>/legal-hold",
    methods=["POST"]
)
@jwt_required()
def apply_legal_hold(policy_id):
    try:
        data = request.get_json(silent=True) or {}

        policy = RetentionService.apply_legal_hold(
            policy_id,
            current_user_id(),
            data.get("reason")
        )

        return jsonify({
            "status": "success",
            "message": "Legal hold applied",
            "policy": serialize_policy(policy)
        }), 200

    except ValueError as error:
        return jsonify({
            "status": "error",
            "message": str(error)
        }), 400

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Unable to apply legal hold"
        }), 500


@retention_bp.route(
    "/policies/<int:policy_id>/legal-hold",
    methods=["DELETE"]
)
@jwt_required()
def release_legal_hold(policy_id):
    try:
        policy = RetentionService.release_legal_hold(
            policy_id,
            current_user_id()
        )

        return jsonify({
            "status": "success",
            "message": "Legal hold released",
            "policy": serialize_policy(policy)
        }), 200

    except ValueError as error:
        return jsonify({
            "status": "error",
            "message": str(error)
        }), 400

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Unable to release legal hold"
        }), 500