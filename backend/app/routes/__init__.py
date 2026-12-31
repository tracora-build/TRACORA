"""Blueprint registry. All blueprints are mounted under ``/api/v1``."""
from flask import Flask

from . import (acquisition_routes, audit_routes, auth_routes, case_routes, custody_routes, dashboard_routes,
               evidence_routes, investigator_routes, mfa_routes, report_routes, transfer_routes, user_routes)

API_PREFIX = "/api/v1"


def register_blueprints(app: Flask) -> None:
    for module in (auth_routes, mfa_routes, user_routes, investigator_routes, case_routes, evidence_routes,
                   acquisition_routes, custody_routes, transfer_routes, audit_routes, report_routes,
                   dashboard_routes):
        app.register_blueprint(module.bp, url_prefix=API_PREFIX)
