from io import BytesIO

from flask import Blueprint, request, jsonify, send_file
from flask_jwt_extended import jwt_required, get_jwt_identity

from app.extensions import db
from app.models.evidence import Evidence
from app.models.case_investigator import CaseInvestigator
from app.services.storage_service import StorageService
from sqlalchemy import or_


evidence_bp = Blueprint(
    "evidence",
    __name__,
    url_prefix="/api/evidence"
)


def get_current_user_id():
    try:
        return int(get_jwt_identity())
    except (TypeError, ValueError):
        return None


def get_authorized_evidence(evidence_id, user_id):
    return (
        Evidence.query
        .join(
            CaseInvestigator,
            Evidence.case_id == CaseInvestigator.case_id
        )
        .filter(
            Evidence.evidence_id == evidence_id,
            Evidence.status == "ACTIVE",
            CaseInvestigator.user_id == user_id,
            CaseInvestigator.invitation_status == "ACCEPTED"
        )
        .first()
    )


# Storage health
@evidence_bp.route("/storage/health", methods=["GET"])
@jwt_required()
def storage_health():
    try:
        client = StorageService._get_client()
        bucket = StorageService._get_bucket()
        client.storage.get_bucket(bucket)

        return jsonify({
            "status": "success",
            "message": "Evidence storage is available"
        }), 200

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Evidence storage is unavailable"
        }), 503


# Upload evidence
@evidence_bp.route("/upload", methods=["POST"])
@jwt_required()
def upload_evidence():
    try:
        user_id = get_current_user_id()

        if user_id is None:
            return jsonify({
                "status": "error",
                "message": "Invalid user identity"
            }), 401

        file = request.files.get("file")
        case_id = request.form.get("case_id", type=int)
        evidence_id = request.form.get("evidence_id", type=int)

        if not file or not case_id or not evidence_id:
            return jsonify({
                "status": "error",
                "message": "File, case_id and evidence_id are required"
            }), 400

        evidence = Evidence.query.filter_by(
            evidence_id=evidence_id,
            case_id=case_id,
            owner_id=user_id,
            status="ACTIVE"
        ).first()

        if not evidence:
            return jsonify({
                "status": "error",
                "message": "Evidence not found or access denied"
            }), 404

        storage_path = StorageService.upload_file(
            file,
            case_id,
            evidence_id
        )

        evidence.storage_path = storage_path
        db.session.commit()

        return jsonify({
            "status": "success",
            "message": "Evidence uploaded successfully",
            "storage_path": storage_path
        }), 201

    except ValueError as error:
        db.session.rollback()
        return jsonify({
            "status": "error",
            "message": str(error)
        }), 400

    except Exception:
        db.session.rollback()
        return jsonify({
            "status": "error",
            "message": "Evidence upload failed"
        }), 500


# Download evidence
@evidence_bp.route("/download/<int:evidence_id>", methods=["GET"])
@jwt_required()
def download_evidence(evidence_id):
    try:
        user_id = get_current_user_id()

        evidence = get_authorized_evidence(
            evidence_id,
            user_id
        )

        if not evidence:
            return jsonify({
                "status": "error",
                "message": "Evidence not found or access denied"
            }), 404

        from app.services.sharing_service import SharingService

        allowed = SharingService.check_permission(
            evidence_id,
            user_id,
            "download"
        )

        if not allowed:
            return jsonify({
                "status": "error",
                "message": "Download permission denied"
            }), 403

        file_data = StorageService.download_file(
            evidence.storage_path
        )

        return send_file(
            BytesIO(file_data),
            as_attachment=True,
            download_name=evidence.original_filename,
            mimetype="application/octet-stream"
        )

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Evidence download failed"
        }), 500


# Generate signed URL
@evidence_bp.route("/signed-url/<int:evidence_id>", methods=["GET"])
@jwt_required()
def generate_signed_url(evidence_id):
    try:
        user_id = get_current_user_id()

        evidence = get_authorized_evidence(
            evidence_id,
            user_id
        )

        if not evidence:
            return jsonify({
                "status": "error",
                "message": "Evidence not found or access denied"
            }), 404

        from app.services.sharing_service import SharingService

        allowed = SharingService.check_permission(
            evidence_id,
            user_id,
            "view"
        )

        if not allowed:
            return jsonify({
                "status": "error",
                "message": "View permission denied"
            }), 403

        signed_url = StorageService.create_signed_url(
            evidence.storage_path
        )

        return jsonify({
            "status": "success",
            "signed_url": signed_url
        }), 200

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Could not generate signed URL"
        }), 500