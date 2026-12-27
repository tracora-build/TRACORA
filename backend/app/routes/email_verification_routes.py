from flask import Blueprint, request, jsonify

from app.services.email_verification_service import EmailVerificationService
from app.models.user import User

email_verification_bp = Blueprint(
    "email_verification",
    __name__,
    url_prefix="/api/auth"
)


@email_verification_bp.route("/verify-email", methods=["POST"])
def verify_email():
    data = request.get_json(silent=True) or {}
    token = data.get("token")

    if not token:
        return jsonify({
            "status": "error",
            "message": "Verification token is required."
        }), 400

    try:
        success, message = EmailVerificationService.verify_email(token)

        if not success:
            return jsonify({
                "status": "error",
                "message": message
            }), 400

        return jsonify({
            "status": "success",
            "message": message
        }), 200

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Email verification failed."
        }), 500


@email_verification_bp.route("/resend-verification", methods=["POST"])
def resend_verification():
    data = request.get_json(silent=True) or {}
    email = data.get("email", "").strip().lower()

    if not email:
        return jsonify({
            "status": "error",
            "message": "Email is required."
        }), 400

    user = User.query.filter_by(email=email).first()

    if not user or user.is_email_verified:
        return jsonify({
            "status": "success",
            "message": "If the account requires verification, an email will be sent."
        }), 200

    try:
        EmailVerificationService.resend_verification(user)

        return jsonify({
            "status": "success",
            "message": "If the account requires verification, an email will be sent."
        }), 200

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Unable to process the request right now."
        }), 500