"""Password hashing, password policy, filename sanitisation and request helpers."""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timezone

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from flask import current_app, request

from ..errors import ValidationError

PASSWORD_MIN_LENGTH = 12
PASSWORD_MAX_LENGTH = 128


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _hasher() -> PasswordHasher:
    hasher = current_app.extensions.get("tracora_hasher")
    if hasher is None:
        cfg = current_app.config
        hasher = PasswordHasher(
            time_cost=cfg["ARGON2_TIME_COST"],
            memory_cost=cfg["ARGON2_MEMORY_COST_KIB"],
            parallelism=cfg["ARGON2_PARALLELISM"],
            hash_len=32,
            salt_len=16,
            type=Type.ID,
        )
        current_app.extensions["tracora_hasher"] = hasher
    return hasher


def hash_password(password: str) -> str:
    return _hasher().hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher().verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    try:
        return _hasher().check_needs_rehash(password_hash)
    except InvalidHashError:
        return True


def dummy_verify(password: str) -> None:
    """Burn comparable CPU time when the account does not exist (timing-attack mitigation)."""
    dummy = current_app.extensions.get("tracora_dummy_hash")
    if dummy is None:
        dummy = hash_password("tracora-dummy-password-for-timing")
        current_app.extensions["tracora_dummy_hash"] = dummy
    verify_password(dummy, password)


def validate_password_strength(password: str, *, email: str | None = None) -> None:
    problems = []
    if not isinstance(password, str) or len(password) < PASSWORD_MIN_LENGTH:
        problems.append(f"Password must be at least {PASSWORD_MIN_LENGTH} characters long.")
    elif len(password) > PASSWORD_MAX_LENGTH:
        problems.append(f"Password must be at most {PASSWORD_MAX_LENGTH} characters long.")
    else:
        if not re.search(r"[a-z]", password):
            problems.append("Password must contain a lowercase letter.")
        if not re.search(r"[A-Z]", password):
            problems.append("Password must contain an uppercase letter.")
        if not re.search(r"\d", password):
            problems.append("Password must contain a digit.")
        if not re.search(r"[^A-Za-z0-9]", password):
            problems.append("Password must contain a special character.")
        if email and email.split("@")[0].lower() in password.lower() and len(email.split("@")[0]) >= 4:
            problems.append("Password must not contain your email name.")
        if len(set(password)) < 5:
            problems.append("Password is too repetitive.")
    if problems:
        raise ValidationError("Password does not meet the security policy.", details={"password": problems})


def sanitize_filename(filename: str, max_length: int = 120) -> str:
    """Return a filesystem/storage-safe name: ASCII, no path parts, no leading dots."""
    if not isinstance(filename, str) or "\x00" in filename:
        raise ValidationError("Invalid filename.", details={"file": "Filename contains illegal characters."})
    name = filename.replace("\\", "/").split("/")[-1]
    name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._-")
    if not name:
        raise ValidationError("Invalid filename.", details={"file": "Filename is empty after sanitisation."})
    stem, dot, ext = name.rpartition(".")
    if not dot:
        stem, ext = name, ""
    stem = re.sub(r"\.+", "_", stem)[: max_length - len(ext) - 1] or "file"
    return f"{stem}.{ext.lower()}" if ext else stem


def get_client_ip() -> str | None:
    if not request:
        return None
    return (request.remote_addr or "")[:64] or None


def get_user_agent() -> str | None:
    ua = request.headers.get("User-Agent") if request else None
    return ua[:255] if ua else None
