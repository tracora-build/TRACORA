from datetime import timedelta

from flask import Blueprint, request, jsonify
from flask_jwt_extended import (
    create_access_token,
    jwt_required,
    get_jwt_identity,
    get_jwt
)

from app.extensions import db
from app.models.user import User
from app.models.mfa_credential import MFACredential

from app.services.auth_service import AuthService
from app.services.email_verification_service import EmailVerificationService
from app.services.mfa_service import MFAService
from app.services.mfa_recovery_service import MFARecoveryService


auth_bp = Blueprint(
    "auth",
    __name__,
    url_prefix="/api/auth"
)


def response(message, data=None, status_code=200):
    return jsonify({
        "status": "success",
        "message": message,
        "data": data or {}
    }), status_code


def error(message, status_code=400):
    return jsonify({
        "status": "error",
        "message": message
    }), status_code


def create_user_access_token(user_id):
    return create_access_token(
        identity=str(user_id),
        additional_claims={"token_type": "access"}
    )


def validate_challenge():
    claims = get_jwt()

    if claims.get("token_type") != "mfa_challenge":
        raise PermissionError("Invalid MFA challenge token.")

    return int(get_jwt_identity())


@auth_bp.route("/register", methods=["POST"])
def register():
    data = request.get_json(silent=True) or {}

    try:
        user = AuthService.register_user(
            full_name=data.get("full_name"),
            email=data.get("email"),
            password=data.get("password")
        )

        EmailVerificationService.create_verification(user)

        return response(
            "Registration successful. Verify your email.",
            {"user_id": user.user_id},
            201
        )

    except ValueError as exc:
        return error(str(exc), 400)

    except Exception:
        db.session.rollback()
        return error("Registration failed.", 500)


@auth_bp.route("/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}

    email = data.get("email")
    password = data.get("password")

    if not email or not password:
        return error("Email and password are required.", 400)

    try:
        user = AuthService.login_user(email, password)

        if not user:
            return error("Invalid email or password.", 401)

        if not user.is_active:
            return error("Account is inactive.", 403)

        if not user.is_email_verified:
            return error("Email verification required.", 403)

        credential = MFACredential.query.filter_by(
            user_id=user.user_id,
            is_enabled=True
        ).first()

        if credential:
            challenge_token = create_access_token(
                identity=str(user.user_id),
                additional_claims={
                    "token_type": "mfa_challenge"
                },
                expires_delta=timedelta(minutes=5)
            )

            return response(
                "MFA verification required.",
                {
                    "mfa_required": True,
                    "mfa_token": challenge_token
                }
            )

        return response(
            "Login successful.",
            {
                "mfa_required": False,
                "access_token": create_user_access_token(
                    user.user_id
                ),
                "user": {
                    "user_id": user.user_id,
                    "full_name": user.full_name,
                    "email": user.email
                }
            }
        )

    except ValueError as exc:
        return error(str(exc), 401)

    except Exception:
        return error("Login failed.", 500)


@auth_bp.route("/mfa-login-verify", methods=["POST"])
@jwt_required()
def verify_mfa_login():
    try:
        user_id = validate_challenge()
        data = request.get_json(silent=True) or {}

        otp = data.get("otp")

        if not otp:
            return error("OTP is required.", 400)

        user = db.session.get(User, user_id)

        if not user or not user.is_active or not user.is_email_verified:
            return error("Account unavailable.", 401)

        verified = MFAService.verify_otp(
            user_id=user_id,
            otp=otp
        )

        if not verified:
            return error("Invalid MFA code.", 401)

        return response(
            "MFA login successful.",
            {
                "access_token": create_user_access_token(user_id),
                "user": {
                    "user_id": user.user_id,
                    "full_name": user.full_name,
                    "email": user.email
                }
            }
        )

    except PermissionError as exc:
        return error(str(exc), 401)

    except Exception:
        return error("MFA verification failed.", 500)


@auth_bp.route("/mfa-recovery-login", methods=["POST"])
@jwt_required()
def recover_mfa_login():
    try:
        user_id = validate_challenge()
        data = request.get_json(silent=True) or {}

        recovery_code = data.get("recovery_code")

        if not recovery_code:
            return error("Recovery code is required.", 400)

        user = db.session.get(User, user_id)

        if not user or not user.is_active or not user.is_email_verified:
            return error("Account unavailable.", 401)

        verified = MFARecoveryService.verify_recovery_code(
            user_id=user_id,
            submitted_code=recovery_code
        )

        if not verified:
            return error(
                "Invalid or already used recovery code.",
                401
            )

        return response(
            "MFA recovery successful.",
            {
                "access_token": create_user_access_token(user_id),
                "user": {
                    "user_id": user.user_id,
                    "full_name": user.full_name,
                    "email": user.email
                }
            }
        )

    except PermissionError as exc:
        return error(str(exc), 401)

    except Exception:
        db.session.rollback()
        return error("MFA recovery failed.", 500)


@auth_bp.route("/me", methods=["GET"])
@jwt_required()
def get_profile():
    claims = get_jwt()

    if claims.get("token_type") != "access":
        return error("Full authentication required.", 401)

    user_id = int(get_jwt_identity())
    user = db.session.get(User, user_id)

    if not user:
        return error("User not found.", 404)

    return response(
        "Profile retrieved.",
        {
            "user_id": user.user_id,
            "full_name": user.full_name,
            "email": user.email,
            "is_email_verified": user.is_email_verified,
            "is_active": user.is_active
        }
    )