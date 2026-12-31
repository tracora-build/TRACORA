"""TOTP credential. The shared secret is stored only as Fernet ciphertext."""
from __future__ import annotations

from ..extensions import db
from .base import iso, ts_col, uuid_fk, uuid_pk


class MFACredential(db.Model):
    __tablename__ = "mfa_credentials"

    id = uuid_pk()
    user_id = uuid_fk("users.id", ondelete="CASCADE", unique=True)
    secret_encrypted = db.Column(db.Text, nullable=False)
    key_id = db.Column(db.String(64), nullable=False)
    is_confirmed = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    # Highest TOTP time-step counter ever accepted: replay protection.
    last_used_counter = db.Column(db.BigInteger, nullable=True)
    failed_attempts = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    locked_until = ts_col(nullable=True, default=False)
    created_at = ts_col()
    confirmed_at = ts_col(nullable=True, default=False)
    last_used_at = ts_col(nullable=True, default=False)

    __table_args__ = (db.CheckConstraint("failed_attempts >= 0", name="ck_mfa_failed_nonneg"),)

    def to_dict(self) -> dict:
        return {"confirmed": self.is_confirmed, "created_at": iso(self.created_at),
                "confirmed_at": iso(self.confirmed_at), "key_id": self.key_id}
