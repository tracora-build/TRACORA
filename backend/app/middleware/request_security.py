"""Request hardening: request ids, JSON size limits, security headers and access logging."""
from __future__ import annotations

import logging
import re
import time
import uuid

from flask import Flask, current_app, g, request

from ..errors import error_response

logger = logging.getLogger("tracora.request")
_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9\-_.]{8,64}$")

API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"


def register_request_security(app: Flask) -> None:
    @app.before_request
    def _prepare_request():
        supplied = request.headers.get("X-Request-ID", "")
        g.request_id = supplied if _REQUEST_ID_RE.match(supplied) else uuid.uuid4().hex
        g.request_started = time.perf_counter()
        if request.method in {"POST", "PUT", "PATCH", "DELETE"} and request.mimetype == "application/json":
            limit = current_app.config["MAX_JSON_BYTES"]
            if (request.content_length or 0) > limit:
                return error_response(413, "payload_too_large", "The JSON body is too large.")
        return None

    @app.after_request
    def _secure_response(response):
        headers = response.headers
        headers["X-Request-ID"] = getattr(g, "request_id", "")
        headers["X-Content-Type-Options"] = "nosniff"
        headers["X-Frame-Options"] = "DENY"
        headers["Referrer-Policy"] = "no-referrer"
        headers["Content-Security-Policy"] = API_CSP
        headers["Permissions-Policy"] = "geolocation=(), camera=(), microphone=()"
        headers["Cross-Origin-Resource-Policy"] = "same-site"
        headers["Cache-Control"] = "no-store"
        headers["Pragma"] = "no-cache"
        if current_app.config.get("HSTS_ENABLED"):
            headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
        headers.pop("Server", None)
        started = getattr(g, "request_started", None)
        if request.path.startswith("/api/") and not current_app.config.get("TESTING"):
            logger.info("request", extra={
                "method": request.method, "path": request.path, "status": response.status_code,
                "duration_ms": round((time.perf_counter() - started) * 1000, 1) if started else None,
                "user_id": str(getattr(getattr(g, "current_user", None), "id", "")) or None,
            })
        return response
