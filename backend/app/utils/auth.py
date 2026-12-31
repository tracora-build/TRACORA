"""Authentication / authorisation decorators and JWT callbacks."""
from __future__ import annotations

import uuid
from datetime import timedelta
from functools import wraps
from typing import Callable

from flask import current_app, g
from flask_jwt_extended import get_jwt, verify_jwt_in_request

from ..db_security import set_rls_context
from ..errors import AuthenticationError, PermissionDenied, StepUpRequired
from ..extensions import db, jwt
from ..middleware.access_control import ACCESS_POLICY_ATTR
from ..models import User, UserSession
from .security import utcnow


def public(fn: Callable) -> Callable:
    """Explicitly mark an endpoint as unauthenticated."""
    setattr(fn, ACCESS_POLICY_ATTR, "public")
    return fn


def register_jwt_callbacks() -> None:
    @jwt.token_in_blocklist_loader
    def _is_revoked(_header, payload) -> bool:
        sid = payload.get("sid")
        try:
            session = db.session.get(UserSession, uuid.UUID(sid)) if sid else None
        except ValueError:
            return True
        return session is None or not session.is_valid


def load_auth_context(*, refresh: bool = False) -> tuple[User, UserSession]:
    verify_jwt_in_request(refresh=refresh)
    claims = get_jwt()
    try:
        user_id = uuid.UUID(claims["sub"])
        session_id = uuid.UUID(claims["sid"])
    except (KeyError, ValueError) as exc:
        raise AuthenticationError("Invalid token.", code="invalid_token") from exc
    user = db.session.get(User, user_id)
    session = db.session.get(UserSession, session_id)
    if user is None or session is None or session.user_id != user.id or not user.is_active:
        raise AuthenticationError("The session is no longer valid.", code="token_revoked")
    g.current_user, g.current_session, g.jwt_claims = user, session, claims
    set_rls_context(user.id, user.has_permission("cases:read_all"))
    return user, session


def current_user() -> User:
    return g.current_user


def current_session() -> UserSession:
    return g.current_session


def has_recent_step_up(session: UserSession) -> bool:
    if session.step_up_at is None:
        return False
    window = timedelta(seconds=current_app.config["STEP_UP_WINDOW_SECONDS"])
    return utcnow() - session.step_up_at <= window


def auth_required(*permissions: str, step_up: bool = False, refresh: bool = False) -> Callable:
    """Require a valid access (or refresh) token plus *all* listed global permissions.

    ``step_up=True`` additionally demands a recent password/MFA re-authentication.
    """

    def decorator(fn: Callable) -> Callable:
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user, session = load_auth_context(refresh=refresh)
            missing = [p for p in permissions if not user.has_permission(p)]
            if missing:
                from ..services import audit_service  # local import: avoid circular dependency
                audit_service.record("authz.permission_denied", category="security", outcome="denied",
                                     actor_id=user.id, details={"required": list(permissions)}, commit=True)
                raise PermissionDenied()
            if step_up and not has_recent_step_up(session):
                raise StepUpRequired()
            return fn(*args, **kwargs)

        setattr(wrapper, ACCESS_POLICY_ATTR, "authenticated")
        wrapper._required_permissions = tuple(permissions)  # introspected by the API-docs coverage test
        wrapper._step_up = step_up
        return wrapper

    return decorator
