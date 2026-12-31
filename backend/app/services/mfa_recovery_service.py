"""MFA recovery codes: random, HMAC-hashed at rest, strictly single use."""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets

from flask import current_app
from sqlalchemy import func, select, update

from ..extensions import db
from ..models import MFARecoveryCode
from ..utils.security import utcnow

_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I ambiguity
_STRIP = re.compile(r"[\s-]")


def normalize(code: str) -> str:
    return _STRIP.sub("", code).upper()


def hash_code(code: str) -> str:
    key = current_app.config["RECOVERY_CODE_PEPPER"].encode()
    return hmac.new(key, normalize(code).encode(), hashlib.sha256).hexdigest()


def generate_codes(user_id) -> list[str]:
    """Replace all existing codes with a fresh batch; plaintext is returned exactly once."""
    db.session.query(MFARecoveryCode).filter(MFARecoveryCode.user_id == user_id).delete(synchronize_session=False)
    codes = []
    for _ in range(current_app.config["MFA_RECOVERY_CODE_COUNT"]):
        raw = "".join(secrets.choice(_ALPHABET) for _ in range(16))
        codes.append("-".join(raw[i:i + 4] for i in range(0, 16, 4)))
    for code in codes:
        db.session.add(MFARecoveryCode(user_id=user_id, code_hash=hash_code(code)))
    db.session.flush()
    return codes


def consume(user_id, code: str) -> bool:
    """Atomically mark a code used. Returns True only for the single caller that wins the race."""
    result = db.session.execute(
        update(MFARecoveryCode)
        .where(MFARecoveryCode.user_id == user_id, MFARecoveryCode.code_hash == hash_code(code),
               MFARecoveryCode.used_at.is_(None))
        .values(used_at=utcnow())
    )
    return result.rowcount == 1


def remaining(user_id) -> int:
    return db.session.execute(select(func.count(MFARecoveryCode.id)).where(
        MFARecoveryCode.user_id == user_id, MFARecoveryCode.used_at.is_(None))).scalar()
