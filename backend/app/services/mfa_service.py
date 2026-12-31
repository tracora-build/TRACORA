"""TOTP multi-factor authentication.

Security properties
-------------------
* Secrets are generated with ``pyotp.random_base32`` (160 bit) and stored Fernet-encrypted with a key id.
* Verification takes a row lock (``SELECT ... FOR UPDATE``) on the credential, so concurrent attempts
  are serialised. The highest accepted time-step counter is persisted; any code whose counter is
  ``<= last_used_counter`` is rejected (replay prevention), including identical concurrent requests.
* Failed attempts (OTP or recovery code) are counted per user and cause a timed lockout.
"""
from __future__ import annotations

import hmac
import time
from datetime import timedelta

import pyotp
from flask import current_app
from sqlalchemy import select

from ..errors import AuthenticationError, ConflictError, RateLimitError, ValidationError
from ..extensions import db
from ..models import MFACredential, MFARecoveryCode, User, UserSession
from ..utils.mfa_encryption import MFAEncryptor
from ..utils.security import utcnow
from . import audit_service, mfa_recovery_service


def _now() -> float:
    """Wall clock used for TOTP time steps (indirection allows deterministic tests)."""
    return time.time()


def _encryptor() -> MFAEncryptor:
    return current_app.extensions["tracora_mfa_encryptor"]


def _lock_credential(user_id) -> MFACredential | None:
    return db.session.execute(
        select(MFACredential).where(MFACredential.user_id == user_id).with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one_or_none()


def begin_setup(user: User) -> dict:
    credential = _lock_credential(user.id)
    if credential and credential.is_confirmed:
        raise ConflictError("MFA is already enabled. Disable it before enrolling again.", code="mfa_already_enabled")
    secret = pyotp.random_base32()
    key_id, encrypted = _encryptor().encrypt(secret)
    if credential is None:
        credential = MFACredential(user_id=user.id, secret_encrypted=encrypted, key_id=key_id)
        db.session.add(credential)
    else:
        credential.secret_encrypted, credential.key_id = encrypted, key_id
        credential.failed_attempts, credential.last_used_counter, credential.locked_until = 0, None, None
        credential.created_at = utcnow()
    audit_service.record("mfa.setup_started", category="security", actor_id=user.id, resource_type="user",
                         resource_id=user.id)
    db.session.commit()
    uri = pyotp.TOTP(secret, interval=current_app.config["MFA_TOTP_INTERVAL"]).provisioning_uri(
        name=user.email, issuer_name=current_app.config["MFA_ISSUER"])
    return {"secret": secret, "provisioning_uri": uri, "issuer": current_app.config["MFA_ISSUER"],
            "digits": 6, "period": current_app.config["MFA_TOTP_INTERVAL"], "algorithm": "SHA1"}


def _match_counter(credential: MFACredential, code: str) -> int | None:
    interval = current_app.config["MFA_TOTP_INTERVAL"]
    window = current_app.config["MFA_TOTP_WINDOW"]
    secret = _encryptor().decrypt(credential.key_id, credential.secret_encrypted)
    totp = pyotp.TOTP(secret, interval=interval)
    now_counter = int(_now() // interval)
    matched = None
    for counter in range(now_counter - window, now_counter + window + 1):
        if hmac.compare_digest(totp.generate_otp(counter), code):
            matched = counter
    return matched


def _check_not_locked(credential: MFACredential, user: User) -> None:
    now = utcnow()
    if credential.locked_until and credential.locked_until > now:
        audit_service.record("mfa.attempt_while_locked", category="security", outcome="denied",
                             actor_id=user.id, resource_type="user", resource_id=user.id)
        db.session.commit()
        retry = int((credential.locked_until - now).total_seconds()) + 1
        raise RateLimitError("Too many failed verification attempts. Try again later.", code="mfa_locked",
                             details={"retry_after_seconds": retry}, headers={"Retry-After": str(retry)})


def _register_failure(credential: MFACredential, user: User, method: str, reason: str) -> None:
    credential.failed_attempts += 1
    locked = credential.failed_attempts >= current_app.config["MFA_MAX_FAILURES"]
    if locked:
        credential.locked_until = utcnow() + timedelta(minutes=current_app.config["MFA_LOCK_MINUTES"])
        credential.failed_attempts = 0
    audit_service.record("mfa.verification_failed", category="security", outcome="failure", actor_id=user.id,
                         resource_type="user", resource_id=user.id,
                         details={"method": method, "reason": reason, "locked": locked})
    db.session.commit()


def verify_second_factor(user: User, *, code: str | None = None, recovery_code: str | None = None,
                         require_confirmed: bool = True) -> str:
    """Verify an OTP or a recovery code. Does NOT commit on success: the caller commits.

    The credential row lock is therefore held until the caller finishes its own work, which closes the
    race window between "code accepted" and "session issued".
    """
    if bool(code) == bool(recovery_code):
        raise ValidationError(details={"code": "Provide exactly one of 'code' or 'recovery_code'."})
    credential = _lock_credential(user.id)
    if credential is None or (require_confirmed and not credential.is_confirmed):
        raise AuthenticationError("Multi-factor authentication is not configured.", code="mfa_not_configured")
    _check_not_locked(credential, user)
    if code is not None:
        if not code.isdigit() or len(code) != 6:
            _register_failure(credential, user, "totp", "malformed")
            raise AuthenticationError("Invalid verification code.", code="invalid_mfa_code")
        counter = _match_counter(credential, code)
        if counter is None:
            _register_failure(credential, user, "totp", "mismatch")
            raise AuthenticationError("Invalid verification code.", code="invalid_mfa_code")
        if credential.last_used_counter is not None and counter <= credential.last_used_counter:
            _register_failure(credential, user, "totp", "replay")
            raise AuthenticationError("Invalid verification code.", code="invalid_mfa_code")
        credential.last_used_counter = counter
        credential.last_used_at = utcnow()
        credential.failed_attempts = 0
        return "totp"
    if not mfa_recovery_service.consume(user.id, recovery_code):
        _register_failure(credential, user, "recovery_code", "mismatch")
        raise AuthenticationError("Invalid recovery code.", code="invalid_recovery_code")
    credential.failed_attempts = 0
    audit_service.record("mfa.recovery_code_used", category="security", actor_id=user.id, resource_type="user",
                         resource_id=user.id, details={"remaining": mfa_recovery_service.remaining(user.id)})
    return "recovery_code"


def confirm_setup(user: User, code: str) -> list[str]:
    credential = _lock_credential(user.id)
    if credential is None:
        raise ConflictError("MFA setup has not been started.", code="mfa_not_started")
    if credential.is_confirmed:
        raise ConflictError("MFA is already enabled.", code="mfa_already_enabled")
    db.session.commit()  # release the lock; verify_second_factor re-acquires it
    verify_second_factor(user, code=code, require_confirmed=False)
    credential = _lock_credential(user.id)
    credential.is_confirmed, credential.confirmed_at = True, utcnow()
    user = db.session.merge(user)
    user.mfa_enabled = True
    codes = mfa_recovery_service.generate_codes(user.id)
    audit_service.record("mfa.enabled", category="security", actor_id=user.id, resource_type="user", resource_id=user.id)
    db.session.commit()
    return codes


def disable(user: User, current_session_id) -> None:
    """Disable MFA. The route requires step-up (password + current factor)."""
    credential = _lock_credential(user.id)
    if credential is None:
        raise ConflictError("MFA is not enabled.", code="mfa_not_enabled")
    db.session.delete(credential)
    db.session.query(MFARecoveryCode).filter(MFARecoveryCode.user_id == user.id).delete(synchronize_session=False)
    user.mfa_enabled = False
    now = utcnow()
    for session in db.session.execute(select(UserSession).where(
            UserSession.user_id == user.id, UserSession.revoked_at.is_(None),
            UserSession.id != current_session_id)).scalars():
        session.revoked_at, session.revoked_reason = now, "mfa_disabled"
    audit_service.record("mfa.disabled", category="security", actor_id=user.id, resource_type="user", resource_id=user.id)
    db.session.commit()


def regenerate_recovery_codes(user: User) -> list[str]:
    if not user.mfa_enabled:
        raise ConflictError("MFA is not enabled.", code="mfa_not_enabled")
    codes = mfa_recovery_service.generate_codes(user.id)
    audit_service.record("mfa.recovery_codes_regenerated", category="security", actor_id=user.id,
                         resource_type="user", resource_id=user.id)
    db.session.commit()
    return codes


def status(user: User) -> dict:
    credential = db.session.execute(select(MFACredential).where(MFACredential.user_id == user.id)).scalar_one_or_none()
    return {"enabled": user.mfa_enabled, "setup_pending": bool(credential and not credential.is_confirmed),
            "recovery_codes_remaining": mfa_recovery_service.remaining(user.id) if user.mfa_enabled else 0,
            "locked": bool(credential and credential.locked_until and credential.locked_until > utcnow())}


def rotate_encryption_keys() -> int:
    """Re-encrypt every secret that is not under the primary key. Returns the number rotated."""
    encryptor, rotated = _encryptor(), 0
    for credential in db.session.execute(select(MFACredential).with_for_update()).scalars():
        if encryptor.needs_rotation(credential.key_id):
            plain = encryptor.decrypt(credential.key_id, credential.secret_encrypted)
            credential.key_id, credential.secret_encrypted = encryptor.encrypt(plain)
            rotated += 1
    audit_service.record("mfa.keys_rotated", category="system", details={"rotated": rotated,
                                                                         "primary_key_id": encryptor.primary_key_id})
    db.session.commit()
    return rotated
