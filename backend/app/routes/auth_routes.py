"""Authentication endpoints (/api/v1/auth/*)."""
from __future__ import annotations

from flask import Blueprint

from ..extensions import limiter
from ..services import auth_service
from ..utils.auth import auth_required, current_session, current_user, public
from ..utils.responses import success
from ..utils.validation import F, json_body

bp = Blueprint("auth", __name__)

PASSWORD = F(required=True, max_len=128, strip=False)
OTP = F(min_len=6, max_len=6, pattern=r"^\d{6}$")
RECOVERY = F(min_len=8, max_len=32)


@bp.post("/auth/register")
@limiter.limit("10 per hour")
@public
def register():
    data = json_body({"email": F("email", required=True), "password": PASSWORD,
                      "full_name": F(required=True, min_len=2, max_len=200)})
    auth_service.register(data["email"], data["password"], data["full_name"])
    return success(message=auth_service.GENERIC_REGISTRATION_MESSAGE, status_code=202)


@bp.post("/auth/verify-email")
@limiter.limit("20 per hour")
@public
def verify_email():
    data = json_body({"token": F(required=True, min_len=20, max_len=200)})
    user = auth_service.verify_email(data["token"])
    return success({"email_verified": True, "account_active": user.is_active},
                   "Email verified." + ("" if user.is_active else " An administrator must activate your account."))


@bp.post("/auth/resend-verification")
@limiter.limit("5 per hour")
@public
def resend_verification():
    data = json_body({"email": F("email", required=True)})
    auth_service.resend_verification(data["email"])
    return success(message="If the account exists and is unverified, a new email has been sent.", status_code=202)


@bp.post("/auth/login")
@limiter.limit("10 per minute")
@public
def login():
    data = json_body({"email": F("email", required=True), "password": PASSWORD})
    result = auth_service.login(data["email"], data["password"])
    if result.get("mfa_required"):
        return success(result, "Multi-factor authentication required.")
    return success(result, "Signed in successfully.")


@bp.post("/auth/login/mfa")
@limiter.limit("10 per minute")
@public
def login_mfa():
    data = json_body({"mfa_token": F(required=True, max_len=1000), "code": OTP, "recovery_code": RECOVERY})
    result = auth_service.login_mfa(data["mfa_token"], data.get("code"), data.get("recovery_code"))
    return success(result, "Signed in successfully.")


@bp.post("/auth/refresh")
@limiter.limit("30 per minute")
@auth_required(refresh=True)
def refresh():
    from flask import g
    return success(auth_service.refresh(current_user(), g.jwt_claims), "Token refreshed.")


@bp.post("/auth/logout")
@auth_required()
def logout():
    auth_service.logout(current_user(), current_session())
    return success(message="Signed out.")


@bp.post("/auth/logout-all")
@auth_required()
def logout_all():
    return success({"sessions_revoked": auth_service.logout_all(current_user())}, "All sessions revoked.")


@bp.get("/auth/sessions")
@auth_required()
def sessions():
    current = current_session().id
    return success({"items": [s.to_dict(current) for s in auth_service.list_sessions(current_user())]})


@bp.delete("/auth/sessions/<uuid:session_id>")
@auth_required()
def revoke_session(session_id):
    auth_service.revoke_session(current_user(), session_id)
    return success(message="Session revoked.")


@bp.post("/auth/password/change")
@limiter.limit("10 per hour")
@auth_required()
def change_password():
    data = json_body({"current_password": PASSWORD, "new_password": PASSWORD})
    auth_service.change_password(current_user(), current_session(), data["current_password"], data["new_password"])
    return success(message="Password changed. Other sessions were signed out.")


@bp.post("/auth/password/forgot")
@limiter.limit("5 per hour")
@public
def forgot_password():
    data = json_body({"email": F("email", required=True)})
    auth_service.request_password_reset(data["email"])
    return success(message="If the account exists, a password reset email has been sent.", status_code=202)


@bp.post("/auth/password/reset")
@limiter.limit("10 per hour")
@public
def reset_password():
    data = json_body({"token": F(required=True, min_len=20, max_len=200), "new_password": PASSWORD})
    auth_service.confirm_password_reset(data["token"], data["new_password"])
    return success(message="Password reset. Please sign in.")


@bp.post("/auth/step-up")
@limiter.limit("10 per minute")
@auth_required()
def step_up():
    data = json_body({"password": PASSWORD, "code": OTP, "recovery_code": RECOVERY})
    result = auth_service.step_up(current_user(), current_session(), data["password"], data.get("code"),
                                  data.get("recovery_code"))
    return success(result, "Re-authentication successful.")
