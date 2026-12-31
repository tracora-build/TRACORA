"""Authentication lifecycle: registration, verification, login (+MFA), token rotation, sessions,
password reset/change and step-up authentication.

Token model
-----------
* Access token (short lived) and refresh token (long lived) both carry the server-side session id
  (``sid``). A session row can be revoked at any moment, which invalidates both tokens immediately.
* Refresh tokens are *rotated* on every use. Only the SHA-256 of the current refresh ``jti`` is kept;
  presenting an older refresh token is treated as theft and revokes every session of the user.
"""
from __future__ import annotations

import logging
import secrets
import uuid
from datetime import timedelta

from flask import current_app
from flask_jwt_extended import create_access_token, create_refresh_token, decode_token
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from ..errors import (AppError, AuthenticationError, ConflictError, PermissionDenied, RateLimitError,
                      ValidationError)
from ..extensions import db
from ..models import EmailVerification, PasswordReset, Role, User, UserSession
from ..models.role import SELF_REGISTRATION_ROLE
from ..utils.hashing import hash_token, new_token
from ..utils.security import (dummy_verify, get_client_ip, get_user_agent, hash_password, password_needs_rehash,
                              utcnow, validate_password_strength, verify_password)
from . import audit_service, email_service, mfa_service

logger = logging.getLogger("tracora.auth")
INVALID_CREDENTIALS = "Invalid email or password."
GENERIC_REGISTRATION_MESSAGE = ("If the address can be registered, a verification email has been sent. "
                                "Check your inbox to continue.")


def _invalid_credentials() -> AuthenticationError:
    return AuthenticationError(INVALID_CREDENTIALS, code="invalid_credentials")


# ------------------------------------------------------------------ registration / verification
def _issue_email_verification(user: User) -> str:
    token = new_token()
    db.session.add(EmailVerification(
        user_id=user.id, token_hash=hash_token(token),
        expires_at=utcnow() + timedelta(hours=current_app.config["EMAIL_VERIFY_TTL_HOURS"])))
    return token


def register(email: str, password: str, full_name: str) -> None:
    if not current_app.config["REGISTRATION_ENABLED"]:
        raise PermissionDenied("Self-registration is disabled.", code="registration_disabled")
    validate_password_strength(password, email=email)
    if db.session.execute(select(User.id).where(User.email == email)).scalar_one_or_none():
        audit_service.record("auth.register_duplicate", category="authentication", outcome="failure",
                             details={"email_domain": email.split("@")[-1]}, commit=True)
        return  # identical response: no account enumeration
    role = db.session.execute(select(Role).where(Role.name == SELF_REGISTRATION_ROLE)).scalar_one()
    user = User(email=email, full_name=full_name, password_hash=hash_password(password), role_id=role.id,
                is_active=False, email_verified=False, password_changed_at=utcnow())
    db.session.add(user)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        return
    token = _issue_email_verification(user)
    audit_service.record("auth.registered", category="authentication", actor_id=user.id, resource_type="user",
                         resource_id=user.id)
    db.session.commit()
    email_service.send_verification_email(user.email, user.full_name, token)


def verify_email(token: str) -> User:
    record = db.session.execute(select(EmailVerification).where(
        EmailVerification.token_hash == hash_token(token)).with_for_update()).scalar_one_or_none()
    if record is None or record.used_at is not None or record.expires_at <= utcnow():
        raise ValidationError("The verification link is invalid or has expired.", code="invalid_verification_token")
    user = db.session.get(User, record.user_id)
    record.used_at = utcnow()
    user.email_verified = True
    if not current_app.config["REQUIRE_ADMIN_ACTIVATION"]:
        user.is_active = True
    audit_service.record("auth.email_verified", category="authentication", actor_id=user.id,
                         resource_type="user", resource_id=user.id,
                         details={"activated": user.is_active})
    db.session.commit()
    return user


def resend_verification(email: str) -> None:
    user = db.session.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if user and not user.email_verified:
        token = _issue_email_verification(user)
        audit_service.record("auth.verification_resent", category="authentication", actor_id=user.id)
        db.session.commit()
        email_service.send_verification_email(user.email, user.full_name, token)


# ------------------------------------------------------------------ sessions and tokens
def _issue_tokens(user: User, session: UserSession) -> dict:
    claims = {"sid": str(session.id)}
    access = create_access_token(identity=str(user.id), additional_claims=claims)
    refresh = create_refresh_token(identity=str(user.id), additional_claims=claims)
    session.refresh_jti_hash = hash_token(decode_token(refresh)["jti"])
    return {
        "access_token": access, "refresh_token": refresh, "token_type": "Bearer",
        "expires_in": int(current_app.config["JWT_ACCESS_TOKEN_EXPIRES"].total_seconds()),
        "session_id": str(session.id),
    }


def _create_session(user: User, *, mfa_verified: bool) -> dict:
    now = utcnow()
    session = UserSession(
        id=uuid.uuid4(), user_id=user.id, refresh_jti_hash="0" * 64, ip_address=get_client_ip(),
        user_agent=get_user_agent(), mfa_verified=mfa_verified, created_at=now, last_used_at=now,
        expires_at=now + current_app.config["JWT_REFRESH_TOKEN_EXPIRES"])
    db.session.add(session)
    tokens = _issue_tokens(user, session)
    user.last_login_at = now
    user.failed_login_count = 0
    user.locked_until = None
    audit_service.record("auth.login_succeeded", category="authentication", actor_id=user.id,
                         resource_type="session", resource_id=session.id, details={"mfa": mfa_verified})
    db.session.commit()
    tokens["user"] = user.to_dict(include_private=True)
    return tokens


def revoke_user_sessions(user_id, *, reason: str, except_session_id=None) -> int:
    stmt = update(UserSession).where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
    if except_session_id is not None:
        stmt = stmt.where(UserSession.id != except_session_id)
    result = db.session.execute(stmt.values(revoked_at=utcnow(), revoked_reason=reason))
    return result.rowcount


def _challenge_serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="tracora-mfa-challenge")


# ------------------------------------------------------------------ login
def _register_password_failure(user: User, reason: str) -> None:
    user.failed_login_count += 1
    locked = user.failed_login_count >= current_app.config["LOGIN_MAX_FAILURES"]
    if locked:
        user.locked_until = utcnow() + timedelta(minutes=current_app.config["LOGIN_LOCK_MINUTES"])
        user.failed_login_count = 0
    audit_service.record("auth.login_failed", category="authentication", outcome="failure", actor_id=user.id,
                         details={"reason": reason, "locked": locked})
    if locked:
        audit_service.record("auth.account_locked", category="security", outcome="failure", actor_id=user.id,
                             details={"minutes": current_app.config["LOGIN_LOCK_MINUTES"]})
    db.session.commit()


def login(email: str, password: str) -> dict:
    user = db.session.execute(select(User).where(User.email == email).with_for_update(of=User)).scalar_one_or_none()
    if user is None:
        dummy_verify(password)
        audit_service.record("auth.login_failed", category="authentication", outcome="failure",
                             details={"reason": "unknown_account"}, commit=True)
        raise _invalid_credentials()
    if user.is_locked():
        dummy_verify(password)
        audit_service.record("auth.login_blocked_locked", category="security", outcome="denied",
                             actor_id=user.id, commit=True)
        raise _invalid_credentials()
    if not verify_password(user.password_hash, password):
        _register_password_failure(user, "bad_password")
        raise _invalid_credentials()
    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    if not user.email_verified:
        audit_service.record("auth.login_denied", category="authentication", outcome="denied", actor_id=user.id,
                             details={"reason": "email_not_verified"}, commit=True)
        raise PermissionDenied("Verify your email address before signing in.", code="email_not_verified")
    if not user.is_active:
        audit_service.record("auth.login_denied", category="authentication", outcome="denied", actor_id=user.id,
                             details={"reason": "inactive"}, commit=True)
        raise PermissionDenied("This account is not active.", code="account_inactive")
    if user.mfa_enabled:
        db.session.commit()
        challenge = _challenge_serializer().dumps({"uid": str(user.id), "n": secrets.token_hex(8)})
        return {"mfa_required": True, "mfa_token": challenge,
                "expires_in": current_app.config["MFA_CHALLENGE_TTL_SECONDS"]}
    return _create_session(user, mfa_verified=False)


def login_mfa(mfa_token: str, code: str | None, recovery_code: str | None) -> dict:
    try:
        payload = _challenge_serializer().loads(mfa_token, max_age=current_app.config["MFA_CHALLENGE_TTL_SECONDS"])
        user_id = uuid.UUID(payload["uid"])
    except (BadSignature, SignatureExpired, KeyError, ValueError) as exc:
        raise AuthenticationError("The MFA challenge is invalid or has expired.", code="invalid_mfa_challenge") from exc
    user = db.session.get(User, user_id)
    if user is None or not user.is_active or not user.mfa_enabled or user.is_locked():
        raise AuthenticationError("The MFA challenge is invalid or has expired.", code="invalid_mfa_challenge")
    method = mfa_service.verify_second_factor(user, code=code, recovery_code=recovery_code)
    tokens = _create_session(user, mfa_verified=True)  # commits (releases the credential lock)
    tokens["mfa_method"] = method
    return tokens


def step_up(user: User, session: UserSession, password: str, code: str | None, recovery_code: str | None) -> dict:
    """Re-authenticate for sensitive operations (password, plus a second factor when MFA is on)."""
    user = db.session.execute(select(User).where(User.id == user.id).with_for_update(of=User)
                              .execution_options(populate_existing=True)).scalar_one()
    if user.is_locked():
        raise RateLimitError("Account temporarily locked.", code="account_locked")
    if not verify_password(user.password_hash, password):
        _register_password_failure(user, "step_up_bad_password")
        raise AuthenticationError("Re-authentication failed.", code="step_up_failed")
    if user.mfa_enabled:
        if not code and not recovery_code:
            db.session.rollback()
            raise ValidationError(details={"code": "A verification code is required."})
        mfa_service.verify_second_factor(user, code=code, recovery_code=recovery_code)
    session = db.session.get(UserSession, session.id)
    session.step_up_at = utcnow()
    audit_service.record("auth.step_up", category="security", actor_id=user.id, resource_type="session",
                         resource_id=session.id)
    db.session.commit()
    return {"step_up_valid_for_seconds": current_app.config["STEP_UP_WINDOW_SECONDS"]}


# ------------------------------------------------------------------ refresh / logout
def refresh(user: User, claims: dict) -> dict:
    session = db.session.execute(
        select(UserSession).where(UserSession.id == uuid.UUID(claims["sid"])).with_for_update()
        .execution_options(populate_existing=True)).scalar_one_or_none()
    if session is None or not session.is_valid:
        raise AuthenticationError("The session is no longer valid.", code="token_revoked")
    if session.refresh_jti_hash != hash_token(claims["jti"]):
        revoked = revoke_user_sessions(user.id, reason="refresh_token_reuse")
        audit_service.record("auth.refresh_reuse_detected", category="security", outcome="failure",
                             actor_id=user.id, resource_type="session", resource_id=session.id,
                             details={"sessions_revoked": revoked})
        db.session.commit()
        logger.warning("refresh_token_reuse_detected", extra={"user_id": str(user.id)})
        raise AuthenticationError("The refresh token was already used. All sessions were revoked.",
                                  code="refresh_token_reuse")
    now = utcnow()
    absolute_cap = session.created_at + current_app.config["SESSION_ABSOLUTE_LIFETIME"]
    if absolute_cap <= now:
        session.revoked_at, session.revoked_reason = now, "absolute_lifetime"
        db.session.commit()
        raise AuthenticationError("The session has expired. Please sign in again.", code="session_expired")
    tokens = _issue_tokens(user, session)
    session.rotation_count += 1
    session.last_used_at = now
    session.expires_at = min(now + current_app.config["JWT_REFRESH_TOKEN_EXPIRES"], absolute_cap)
    audit_service.record("auth.token_refreshed", category="authentication", actor_id=user.id,
                         resource_type="session", resource_id=session.id)
    db.session.commit()
    return tokens


def logout(user: User, session: UserSession) -> None:
    session.revoked_at, session.revoked_reason = utcnow(), "logout"
    audit_service.record("auth.logout", category="authentication", actor_id=user.id, resource_type="session",
                         resource_id=session.id)
    db.session.commit()


def logout_all(user: User) -> int:
    count = revoke_user_sessions(user.id, reason="logout_all")
    audit_service.record("auth.logout_all", category="authentication", actor_id=user.id,
                         details={"sessions_revoked": count})
    db.session.commit()
    return count


def list_sessions(user: User) -> list[UserSession]:
    return db.session.execute(select(UserSession).where(
        UserSession.user_id == user.id, UserSession.revoked_at.is_(None), UserSession.expires_at > utcnow())
        .order_by(UserSession.created_at.desc())).scalars().all()


def revoke_session(user: User, session_id) -> None:
    session = db.session.get(UserSession, session_id)
    if session is None or session.user_id != user.id:
        raise AppError("Session not found.", code="not_found", status_code=404)
    if session.revoked_at is None:
        session.revoked_at, session.revoked_reason = utcnow(), "user_revoked"
        audit_service.record("auth.session_revoked", category="security", actor_id=user.id,
                             resource_type="session", resource_id=session.id)
        db.session.commit()


# ------------------------------------------------------------------ passwords
def change_password(user: User, session: UserSession, current_password: str, new_password: str) -> None:
    user = db.session.execute(select(User).where(User.id == user.id).with_for_update(of=User)
                              .execution_options(populate_existing=True)).scalar_one()
    if not verify_password(user.password_hash, current_password):
        _register_password_failure(user, "change_password_bad_current")
        raise AuthenticationError("The current password is incorrect.", code="invalid_credentials")
    validate_password_strength(new_password, email=user.email)
    if verify_password(user.password_hash, new_password):
        raise ValidationError(details={"new_password": "The new password must differ from the current one."})
    user.password_hash = hash_password(new_password)
    user.password_changed_at = utcnow()
    revoked = revoke_user_sessions(user.id, reason="password_changed", except_session_id=session.id)
    audit_service.record("auth.password_changed", category="security", actor_id=user.id, resource_type="user",
                         resource_id=user.id, details={"sessions_revoked": revoked})
    db.session.commit()
    email_service.send_security_notice(user.email, user.full_name, "Your TRACORA password was changed.")


def request_password_reset(email: str) -> None:
    user = db.session.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if user is None or not user.email_verified:
        dummy_verify("x")
        audit_service.record("auth.password_reset_requested", category="authentication", outcome="failure",
                             details={"reason": "unknown_or_unverified"}, commit=True)
        return
    token = new_token()
    db.session.add(PasswordReset(
        user_id=user.id, token_hash=hash_token(token), requested_ip=get_client_ip(),
        expires_at=utcnow() + timedelta(minutes=current_app.config["PASSWORD_RESET_TTL_MINUTES"])))
    audit_service.record("auth.password_reset_requested", category="authentication", actor_id=user.id)
    db.session.commit()
    email_service.send_password_reset_email(user.email, user.full_name, token)


def confirm_password_reset(token: str, new_password: str) -> None:
    record = db.session.execute(select(PasswordReset).where(
        PasswordReset.token_hash == hash_token(token)).with_for_update()).scalar_one_or_none()
    if record is None or record.used_at is not None or record.expires_at <= utcnow():
        raise ValidationError("The reset link is invalid or has expired.", code="invalid_reset_token")
    user = db.session.get(User, record.user_id)
    validate_password_strength(new_password, email=user.email)
    user.password_hash = hash_password(new_password)
    user.password_changed_at = utcnow()
    user.failed_login_count, user.locked_until = 0, None
    record.used_at = utcnow()
    for other in db.session.execute(select(PasswordReset).where(
            PasswordReset.user_id == user.id, PasswordReset.used_at.is_(None))).scalars():
        other.used_at = utcnow()
    revoked = revoke_user_sessions(user.id, reason="password_reset")
    audit_service.record("auth.password_reset_completed", category="security", actor_id=user.id,
                         resource_type="user", resource_id=user.id, details={"sessions_revoked": revoked})
    db.session.commit()
    email_service.send_security_notice(user.email, user.full_name, "Your TRACORA password was reset.")


def purge_expired() -> dict:
    """Housekeeping used by ``flask purge-expired``."""
    now = utcnow()
    sessions = db.session.query(UserSession).filter(UserSession.expires_at < now - timedelta(days=30)).delete()
    verifs = db.session.query(EmailVerification).filter(EmailVerification.expires_at < now - timedelta(days=7)).delete()
    resets = db.session.query(PasswordReset).filter(PasswordReset.expires_at < now - timedelta(days=7)).delete()
    db.session.commit()
    return {"sessions": sessions, "email_verifications": verifs, "password_resets": resets}


__all__ = ["register", "verify_email", "login", "login_mfa", "refresh", "logout", "step_up", "ConflictError"]
