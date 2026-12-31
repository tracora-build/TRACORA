"""Deny-by-default enforcement.

Every ``/api/*`` view function must be explicitly decorated with ``@public`` or ``@auth_required``
(see ``app.utils.auth``). A route registered without a declared access policy is refused with 403,
so a forgotten decorator can never silently expose an endpoint.
"""
from __future__ import annotations

import logging

from flask import Flask, request

from ..errors import PermissionDenied

logger = logging.getLogger("tracora.access")
ACCESS_POLICY_ATTR = "_access_policy"
VALID_POLICIES = {"public", "authenticated"}


def register_access_control(app: Flask) -> None:
    @app.before_request
    def _deny_by_default():
        if request.method == "OPTIONS" or not request.path.startswith("/api/"):
            return None
        if request.endpoint is None:
            return None  # unknown route -> regular 404 handling
        view = app.view_functions.get(request.endpoint)
        if getattr(view, ACCESS_POLICY_ATTR, None) not in VALID_POLICIES:
            logger.error("route_without_access_policy", extra={"endpoint": request.endpoint})
            raise PermissionDenied("Access to this endpoint is denied.", code="access_policy_missing")
        return None
