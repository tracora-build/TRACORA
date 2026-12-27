from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required, get_jwt_identity

from app.extensions import db
from app.models.evidence import Evidence
from app.models.case import Case
from app.models.case_investigator import CaseInvestigator
from app.services.audit_service import AuditService

audit_bp = Blueprint("audit", __name__, url_prefix="/api/audit")


def current_user_id():
    return int(get_jwt_identity())


def serialize_log(log):
    return {
        "log_id": log.log_id,
        "user_id": log.user_id,
        "case_id": log.case_id,
        "evidence_id": log.evidence_id,
        "action": log.action,
        "timestamp": log.timestamp.isoformat() if log.timestamp else None,
        "result": log.result,
        "ip_address": log.ip_address,
        "previous_hash": log.previous_hash,
        "current_hash": log.current_hash
    }


def serialize_checkpoint(checkpoint):
    return {
        "checkpoint_id": checkpoint.checkpoint_id,
        "case_id": checkpoint.case_id,
        "checkpoint_hash": checkpoint.checkpoint_hash,
        "total_logs": checkpoint.total_logs,
        "created_at": (
            checkpoint.created_at.isoformat()
            if checkpoint.created_at else None
        )
    }


def has_case_access(case_id, user_id):
    return CaseInvestigator.query.filter_by(
        case_id=case_id,
        user_id=user_id,
        invitation_status="ACCEPTED"
    ).first() is not None


@audit_bp.route("/evidence/<int:evidence_id>/history", methods=["GET"])
@jwt_required()
def evidence_history(evidence_id):
    user_id = current_user_id()

    evidence = Evidence.query.filter_by(
        evidence_id=evidence_id,
        status="ACTIVE"
    ).first()

    if not evidence or not has_case_access(evidence.case_id, user_id):
        return jsonify({"status": "error", "message": "Access denied"}), 403

    from app.services.sharing_service import SharingService

    if not SharingService.check_permission(evidence_id, user_id, "view"):
        return jsonify({"status": "error", "message": "View permission denied"}), 403

    logs = AuditService.get_evidence_history(evidence_id)

    return jsonify({
        "status": "success",
        "history": [serialize_log(log) for log in logs]
    }), 200


@audit_bp.route("/cases/<int:case_id>/history", methods=["GET"])
@jwt_required()
def case_history(case_id):
    user_id = current_user_id()

    if not has_case_access(case_id, user_id):
        return jsonify({"status": "error", "message": "Access denied"}), 403

    logs = AuditService.get_case_history(case_id)

    return jsonify({
        "status": "success",
        "history": [serialize_log(log) for log in logs]
    }), 200


@audit_bp.route("/verify-chain", methods=["GET"])
@jwt_required()
def verify_chain():
    user_id = current_user_id()

    # Global verification is restricted to an authenticated user.
    # This verifies the complete audit chain.
    valid = AuditService.verify_chain()

    return jsonify({
        "status": "success",
        "chain_valid": valid
    }), 200


@audit_bp.route("/checkpoints", methods=["POST"])
@jwt_required()
def create_checkpoint():
    data = request.get_json(silent=True) or {}
    case_id = data.get("case_id")

    if case_id is not None:
        if not has_case_access(int(case_id), current_user_id()):
            return jsonify({"status": "error", "message": "Access denied"}), 403

    checkpoint = AuditService.create_checkpoint(
        case_id=int(case_id) if case_id is not None else None
    )

    return jsonify({
        "status": "success",
        "checkpoint": serialize_checkpoint(checkpoint)
    }), 201


@audit_bp.route(
    "/checkpoints/<int:checkpoint_id>/verify",
    methods=["GET"]
)
@jwt_required()
def verify_checkpoint(checkpoint_id):
    from app.models.audit_checkpoint import AuditCheckpoint

    checkpoint = db.session.get(AuditCheckpoint, checkpoint_id)

    if not checkpoint:
        return jsonify({"status": "error", "message": "Checkpoint not found"}), 404

    if checkpoint.case_id is not None and not has_case_access(
        checkpoint.case_id, current_user_id()
    ):
        return jsonify({"status": "error", "message": "Access denied"}), 403

    valid = AuditService.verify_checkpoint(checkpoint_id)

    return jsonify({
        "status": "success",
        "checkpoint_valid": valid
    }), 200