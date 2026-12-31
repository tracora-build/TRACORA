"""Single-use MFA recovery codes (stored as keyed HMAC-SHA-256 digests)."""
from __future__ import annotations

from ..extensions import db
from .base import ts_col, uuid_fk, uuid_pk


class MFARecoveryCode(db.Model):
    __tablename__ = "mfa_recovery_codes"

    id = uuid_pk()
    user_id = uuid_fk("users.id", ondelete="CASCADE")
    code_hash = db.Column(db.String(64), nullable=False)
    used_at = ts_col(nullable=True, default=False)
    created_at = ts_col()

    __table_args__ = (db.UniqueConstraint("user_id", "code_hash", name="uq_mfa_recovery_user_hash"),)
