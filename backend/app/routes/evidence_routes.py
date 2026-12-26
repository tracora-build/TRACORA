from flask import Blueprint, request, jsonify
from app.services.storage_service import StorageService

evidence_bp = Blueprint("evidence", __name__, url_prefix="/api/evidence")


@evidence_bp.route("/storage/health", methods=["GET"])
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