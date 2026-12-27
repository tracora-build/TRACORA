from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity

from app.services.transfer_service import TransferService

transfer_bp = Blueprint(
    "transfers",
    __name__,
    url_prefix="/api/transfers"
)


def serialize_transfer(t):
    return {
        "transfer_id": t.transfer_id,
        "evidence_id": t.evidence_id,
        "case_id": t.case_id,
        "sender_id": t.sender_id,
        "receiver_id": t.receiver_id,
        "original_hash": t.original_hash,
        "received_hash": t.received_hash,
        "transfer_status": t.transfer_status,
        "receipt_verified": t.receipt_verified,
        "notes": t.notes
    }


@transfer_bp.route("/", methods=["POST"])
@jwt_required()
def initiate_transfer():
    try:
        data = request.get_json(silent=True) or {}

        transfer = TransferService.initiate_transfer(
            int(data["evidence_id"]),
            int(get_jwt_identity()),
            int(data["receiver_id"]),
            data.get("notes")
        )

        return jsonify({
            "status": "success",
            "transfer": serialize_transfer(transfer)
        }), 201

    except (ValueError, KeyError, TypeError) as error:
        return jsonify({"status": "error", "message": str(error)}), 400

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Transfer initiation failed"
        }), 500


@transfer_bp.route("/<int:transfer_id>/verify", methods=["POST"])
@jwt_required()
def verify_transfer_receipt(transfer_id):
    try:
        transfer = TransferService.verify_receipt(
            transfer_id,
            int(get_jwt_identity())
        )

        return jsonify({
            "status": "success",
            "transfer": serialize_transfer(transfer)
        }), 200

    except ValueError as error:
        return jsonify({"status": "error", "message": str(error)}), 400

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Receipt verification failed"
        }), 500


@transfer_bp.route("/<int:transfer_id>", methods=["GET"])
@jwt_required()
def get_transfer(transfer_id):
    try:
        transfer = TransferService.get_transfer(
            transfer_id,
            int(get_jwt_identity())
        )

        return jsonify({
            "status": "success",
            "transfer": serialize_transfer(transfer)
        }), 200

    except ValueError as error:
        return jsonify({"status": "error", "message": str(error)}), 404

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Unable to retrieve transfer"
        }), 500