from datetime import datetime

from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity

from app.services.evidence_acquisition_service import EvidenceAcquisitionService

evidence_acquisition_bp = Blueprint(
    "evidence_acquisition",
    __name__,
    url_prefix="/api/acquisition"
)


@evidence_acquisition_bp.route("/upload", methods=["POST"])
@jwt_required()
def acquire_evidence():
    user_id = int(get_jwt_identity())

    evidence_file = request.files.get("file")
    case_id = request.form.get("case_id", type=int)
    evidence_name = request.form.get("evidence_name")

    if not evidence_file or not case_id or not evidence_name:
        return jsonify({
            "status": "error",
            "message": "File, case_id and evidence_name are required."
        }), 400

    collected_at = None
    collected_at_value = request.form.get("collected_at")

    if collected_at_value:
        try:
            collected_at = datetime.fromisoformat(
                collected_at_value.replace("Z", "+00:00")
            )
        except ValueError:
            return jsonify({
                "status": "error",
                "message": "Invalid collected_at datetime format."
            }), 400

    try:
        result = EvidenceAcquisitionService.acquire_evidence(
            user_id=user_id,
            case_id=case_id,
            file=evidence_file,
            evidence_name=evidence_name,
            evidence_type=request.form.get("evidence_type"),
            description=request.form.get("description"),
            collection_source=request.form.get("collection_source"),
            collected_at=collected_at
        )

        if result.get("duplicate"):
            return jsonify({
                "status": "error",
                "message": "Duplicate evidence detected.",
                "duplicate_evidence_id": result["evidence_id"],
                "sha256_hash": result["sha256_hash"]
            }), 409

        return jsonify({
            "status": "success",
            "message": "Evidence acquired successfully.",
            "evidence": result
        }), 201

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
            "message": "Evidence acquisition failed."
        }), 500


@evidence_acquisition_bp.route(
    "/<int:evidence_id>/verify-integrity",
    methods=["POST"]
)
@jwt_required()
def verify_evidence_integrity(evidence_id):
    user_id = int(get_jwt_identity())

    try:
        result = EvidenceAcquisitionService.verify_integrity(
            evidence_id=evidence_id,
            user_id=user_id
        )

        return jsonify({
            "status": "success",
            "message": (
                "Evidence integrity verified."
                if result["integrity_verified"]
                else "Evidence integrity verification failed."
            ),
            "verification": result
        }), 200

    except PermissionError as error:
        return jsonify({
            "status": "error",
            "message": str(error)
        }), 403

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Unable to verify evidence integrity."
        }), 500