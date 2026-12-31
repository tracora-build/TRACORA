"""Dashboard analytics (permission-scoped)."""
from __future__ import annotations

from flask import Blueprint

from ..services import dashboard_service
from ..utils.auth import auth_required, current_user
from ..utils.responses import success

bp = Blueprint("dashboard", __name__)


@bp.get("/dashboard")
@auth_required()
def dashboard():
    return success(dashboard_service.build_dashboard(current_user()))
