from io import BytesIO

from flask import Blueprint, jsonify, request, send_file
from flask_jwt_extended import jwt_required, get_jwt_identity

from app.services.version_service import VersionService


version_bp = Blueprint(
    "versions",
    __name__,
    url_prefix="/api/evidence"
)


def current_user_id():
    return int(get_jwt_identity())


def serialize_version(version):
    return {
        "version_id": version.version_id,
        "evidence_id": version.evidence_id,
        "version_number": version.version_number,
        "storage_path": version.storage_path,
        "sha256_hash": version.sha256_hash,
        "file_size": version.file_size,
        "version_type": version.version_type,
        "description": version.description,
        "created_by": version.created_by,
        "created_at": (
            version.created_at.isoformat()
            if version.created_at else None
        )
    }


@version_bp.route(
    "/<int:evidence_id>/preserve-original",
    methods=["POST"]
)
@jwt_required()
def preserve_original(evidence_id):
    try:
        version = VersionService.preserve_original(
            evidence_id,
            current_user_id()
        )

        return jsonify({
            "status": "success",
            "message": "Original evidence preserved",
            "version": serialize_version(version)
        }), 201

    except ValueError as error:
        return jsonify({
            "status": "error",
            "message": str(error)
        }), 400

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Original preservation failed"
        }), 500


@version_bp.route(
    "/<int:evidence_id>/working-copy",
    methods=["POST"]
)
@jwt_required()
def create_working_copy(evidence_id):
    try:
        data = request.get_json(silent=True) or {}

        version = VersionService.create_working_copy(
            evidence_id,
            current_user_id(),
            data.get("description")
        )

        return jsonify({
            "status": "success",
            "message": "Working copy created",
            "version": serialize_version(version)
        }), 201

    except ValueError as error:
        return jsonify({
            "status": "error",
            "message": str(error)
        }), 400

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Working copy creation failed"
        }), 500


@version_bp.route(
    "/<int:evidence_id>/modified-copy",
    methods=["POST"]
)
@jwt_required()
def upload_modified_copy(evidence_id):
    try:
        file = request.files.get("file")
        description = request.form.get("description")

        version = VersionService.upload_modified_copy(
            evidence_id,
            current_user_id(),
            file,
            description
        )

        return jsonify({
            "status": "success",
            "message": "Modified working copy uploaded",
            "version": serialize_version(version)
        }), 201

    except ValueError as error:
        return jsonify({
            "status": "error",
            "message": str(error)
        }), 400

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Modified copy upload failed"
        }), 500


@version_bp.route(
    "/<int:evidence_id>/versions",
    methods=["GET"]
)
@jwt_required()
def get_versions(evidence_id):
    try:
        versions = VersionService.get_versions(
            evidence_id,
            current_user_id()
        )

        return jsonify({
            "status": "success",
            "versions": [
                serialize_version(version)
                for version in versions
            ]
        }), 200

    except ValueError as error:
        return jsonify({
            "status": "error",
            "message": str(error)
        }), 404

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Unable to retrieve versions"
        }), 500


@version_bp.route(
    "/versions/<int:version_id>/download",
    methods=["GET"]
)
@jwt_required()
def download_version(version_id):
    try:
        version, file_data = VersionService.get_version_file(
            version_id,
            current_user_id()
        )

        return send_file(
            BytesIO(file_data),
            as_attachment=True,
            download_name=f"evidence_{version.evidence_id}_v{version.version_number}",
            mimetype="application/octet-stream"
        )

    except ValueError as error:
        return jsonify({
            "status": "error",
            "message": str(error)
        }), 404

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Version download failed"
        }), 500