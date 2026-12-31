"""MFA management endpoints (/api/v1/mfa/*). Login challenge lives in auth_routes (/auth/login/mfa)."""
from __future__ import annotations

from flask import Blueprint

from ..extensions import limiter
from ..services import mfa_service
from ..utils.auth import auth_required, current_session, current_user
from ..utils.responses import success
from ..utils.validation import F, json_body

bp = Blueprint("mfa", __name__)


@bp.get("/mfa/status")
@auth_required()
def status():
    return success(mfa_service.status(current_user()))


@bp.post("/mfa/setup")
@limiter.limit("10 per hour")
@auth_required(step_up=True)
def setup():
    return success(mfa_service.begin_setup(current_user()),
                   "Scan the QR/URI with an authenticator app, then confirm with a code.", 201)


@bp.post("/mfa/confirm")
@limiter.limit("20 per hour")
@auth_required()
def confirm():
    data = json_body({"code": F(required=True, pattern=r"^\d{6}$")})
    codes = mfa_service.confirm_setup(current_user(), data["code"])
    return success({"recovery_codes": codes, "note": "Store these codes safely; they are shown only once."},
                   "MFA enabled.")


@bp.post("/mfa/disable")
@limiter.limit("10 per hour")
@auth_required(step_up=True)
def disable():
    mfa_service.disable(current_user(), current_session().id)
    return success(message="MFA disabled. Other sessions were signed out.")


@bp.post("/mfa/recovery-codes/regenerate")
@limiter.limit("10 per hour")
@auth_required(step_up=True)
def regenerate():
    codes = mfa_service.regenerate_recovery_codes(current_user())
    return success({"recovery_codes": codes}, "Recovery codes regenerated. Previous codes are no longer valid.")
