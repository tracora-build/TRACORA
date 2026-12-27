from flask import Blueprint, request, jsonify

from app.services.password_reset_service import PasswordResetService
from app.services.email_service import EmailService


password_reset_bp = Blueprint(
    "password_reset",
    __name__,
    url_prefix="/api/auth"
)


@password_reset_bp.route("/forgot-password", methods=["POST"])
def forgot_password():
    data = request.get_json(silent=True) or {}

    email = data.get("email")

    if not email:
        return jsonify({
            "status": "error",
            "message": "Email is required."
        }), 400

    try:
        token = PasswordResetService.create_reset_request(email)

        if token:
            EmailService.send_password_reset_email(
                recipient=email.strip().lower(),
                token=token
            )

        # Same response whether account exists or not.
        return jsonify({
            "status": "success",
            "message": (
                "If the account exists, password reset instructions "
                "will be sent to its registered email."
            )
        }), 200

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Unable to process password reset request."
        }), 500


@password_reset_bp.route("/reset-password", methods=["POST"])
def reset_password():
    data = request.get_json(silent=True) or {}

    token = data.get("token")
    new_password = data.get("new_password")

    if not token or not new_password:
        return jsonify({
            "status": "error",
            "message": "Token and new password are required."
        }), 400

    try:
        PasswordResetService.reset_password(
            token=token,
            new_password=new_password
        )

        return jsonify({
            "status": "success",
            "message": "Password reset successfully."
        }), 200

    except ValueError as error:
        return jsonify({
            "status": "error",
            "message": str(error)
        }), 400

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Unable to reset password."
        }), 500