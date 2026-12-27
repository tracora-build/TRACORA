from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity, get_jwt

from app.services.mfa_service import MFAService
from app.services.mfa_recovery_service import MFARecoveryService


mfa_bp = Blueprint(
    "mfa",
    __name__,
    url_prefix="/api/mfa"
)


def current_user_id():
    claims = get_jwt()

    if claims.get("token_type") != "access":
        raise PermissionError("Full authentication required.")

    return int(get_jwt_identity())


@mfa_bp.route("/setup", methods=["POST"])
@jwt_required()
def setup_mfa():
    try:
        user_id = current_user_id()

        result = MFAService.setup_mfa(user_id)

        return jsonify({
            "status": "success",
            "message": "MFA setup initiated.",
            "data": result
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
            "message": "Unable to initialize MFA."
        }), 500


@mfa_bp.route("/confirm", methods=["POST"])
@jwt_required()
def confirm_mfa():
    try:
        user_id = current_user_id()
        data = request.get_json(silent=True) or {}

        otp = data.get("otp")

        if not otp:
            return jsonify({
                "status": "error",
                "message": "OTP is required."
            }), 400

        result = MFAService.confirm_setup(
            user_id=user_id,
            otp=otp
        )

        return jsonify({
            "status": "success",
            "message": "MFA enabled successfully.",
            "data": result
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
            "message": "MFA confirmation failed."
        }), 500


@mfa_bp.route("/verify", methods=["POST"])
@jwt_required()
def verify_mfa():
    try:
        user_id = current_user_id()
        data = request.get_json(silent=True) or {}

        otp = data.get("otp")

        if not otp:
            return jsonify({
                "status": "error",
                "message": "OTP is required."
            }), 400

        verified = MFAService.verify_otp(
            user_id=user_id,
            otp=otp
        )

        if not verified:
            return jsonify({
                "status": "error",
                "message": "Invalid MFA code."
            }), 401

        return jsonify({
            "status": "success",
            "message": "MFA verification successful."
        }), 200

    except PermissionError as error:
        return jsonify({
            "status": "error",
            "message": str(error)
        }), 403

    except Exception:
        return jsonify({
            "status": "error",
            "message": "MFA verification failed."
        }), 500


@mfa_bp.route("/recovery-codes", methods=["POST"])
@jwt_required()
def generate_recovery_codes():
    try:
        user_id = current_user_id()

        codes = MFARecoveryService.generate_recovery_codes(
            user_id
        )

        return jsonify({
            "status": "success",
            "message": "Save these recovery codes securely. They are shown only once.",
            "recovery_codes": codes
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
            "message": "Unable to generate recovery codes."
        }), 500


@mfa_bp.route("/recovery-verify", methods=["POST"])
@jwt_required()
def verify_recovery_code():
    try:
        user_id = current_user_id()
        data = request.get_json(silent=True) or {}

        code = data.get("recovery_code")

        if not code:
            return jsonify({
                "status": "error",
                "message": "Recovery code is required."
            }), 400

        verified = MFARecoveryService.verify_recovery_code(
            user_id=user_id,
            submitted_code=code
        )

        if not verified:
            return jsonify({
                "status": "error",
                "message": "Invalid or already used recovery code."
            }), 401

        return jsonify({
            "status": "success",
            "message": "Recovery code accepted."
        }), 200

    except PermissionError as error:
        return jsonify({
            "status": "error",
            "message": str(error)
        }), 403

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Recovery verification failed."
        }), 500