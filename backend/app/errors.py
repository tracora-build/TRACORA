"""Application exceptions and centralised error handling.

Every error leaves the API in the unified format::

    {"status": "error", "code": "...", "message": "...", "details": {...}}
"""
from __future__ import annotations

import logging
from typing import Any

from flask import Flask, g, jsonify
from sqlalchemy.exc import IntegrityError, OperationalError
from werkzeug.exceptions import HTTPException

from .extensions import db, jwt

logger = logging.getLogger("tracora.errors")


class AppError(Exception):
    status_code = 400
    code = "bad_request"
    message = "The request could not be processed."

    def __init__(self, message: str | None = None, *, code: str | None = None,
                 details: dict[str, Any] | None = None, status_code: int | None = None,
                 headers: dict[str, str] | None = None) -> None:
        super().__init__(message or self.message)
        self.message = message or self.message
        self.code = code or self.code
        self.details = details or {}
        self.status_code = status_code or self.status_code
        self.headers = headers or {}


class ValidationError(AppError):
    status_code = 422
    code = "validation_error"
    message = "Invalid request."


class AuthenticationError(AppError):
    status_code = 401
    code = "authentication_failed"
    message = "Authentication failed."


class PermissionDenied(AppError):
    status_code = 403
    code = "forbidden"
    message = "You do not have permission to perform this action."


class StepUpRequired(PermissionDenied):
    code = "step_up_required"
    message = "Recent re-authentication is required for this action."


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"
    message = "Resource not found."


class ConflictError(AppError):
    status_code = 409
    code = "conflict"
    message = "The request conflicts with the current state of the resource."


class RateLimitError(AppError):
    status_code = 429
    code = "rate_limited"
    message = "Too many requests."


class StorageError(AppError):
    status_code = 502
    code = "storage_error"
    message = "The evidence storage service failed."


class ServiceUnavailable(AppError):
    status_code = 503
    code = "service_unavailable"
    message = "A required service is temporarily unavailable."


def error_response(status_code: int, code: str, message: str, details: dict | None = None,
                   headers: dict[str, str] | None = None):
    body: dict[str, Any] = {"status": "error", "code": code, "message": message, "details": details or {}}
    request_id = getattr(g, "request_id", None)
    if request_id:
        body["request_id"] = request_id
    response = jsonify(body)
    response.status_code = status_code
    for key, value in (headers or {}).items():
        response.headers[key] = value
    return response


def register_error_handlers(app: Flask) -> None:
    @app.errorhandler(AppError)
    def handle_app_error(err: AppError):
        db.session.rollback()
        return error_response(err.status_code, err.code, err.message, err.details, err.headers)

    @app.errorhandler(HTTPException)
    def handle_http_error(err: HTTPException):
        db.session.rollback()
        code = {
            400: "bad_request", 401: "unauthorized", 403: "forbidden", 404: "not_found",
            405: "method_not_allowed", 413: "payload_too_large", 415: "unsupported_media_type",
            429: "rate_limited",
        }.get(err.code or 500, "http_error")
        message = {
            404: "Resource not found.", 405: "Method not allowed.",
            413: "The request body is too large.", 429: "Too many requests. Please retry later.",
        }.get(err.code or 500, err.description or "HTTP error.")
        headers = {}
        if err.code == 429 and getattr(err, "get_headers", None):
            headers = {k: v for k, v in err.get_headers() if k.lower() == "retry-after"}
        return error_response(err.code or 500, code, message, headers=headers)

    @app.errorhandler(IntegrityError)
    def handle_integrity(err: IntegrityError):
        db.session.rollback()
        logger.warning("integrity_error", extra={"error_class": "IntegrityError"})
        return error_response(409, "conflict", "The request conflicts with existing data.")

    @app.errorhandler(OperationalError)
    def handle_operational(err: OperationalError):
        db.session.rollback()
        logger.error("database_operational_error")
        return error_response(503, "service_unavailable", "The database is temporarily unavailable.")

    @app.errorhandler(Exception)
    def handle_unexpected(err: Exception):
        db.session.rollback()
        logger.exception("unhandled_exception")
        return error_response(500, "internal_error", "An unexpected error occurred.")

    # ---- flask-jwt-extended callbacks: never leak token internals
    @jwt.unauthorized_loader
    def _missing(reason: str):
        return error_response(401, "authentication_required", "Authentication is required.")

    @jwt.invalid_token_loader
    def _invalid(reason: str):
        return error_response(401, "invalid_token", "The access token is invalid.")

    @jwt.expired_token_loader
    def _expired(header, payload):
        return error_response(401, "token_expired", "The token has expired.")

    @jwt.revoked_token_loader
    def _revoked(header, payload):
        return error_response(401, "token_revoked", "The session is no longer valid.")

    @jwt.needs_fresh_token_loader
    def _fresh(header, payload):
        return error_response(401, "fresh_token_required", "A fresh token is required.")
