"""Email verification tokens (stored hashed, single use)."""
from __future__ import annotations

from ..extensions import db
from .base import ts_col, uuid_fk, uuid_pk


class EmailVerification(db.Model):
    __tablename__ = "email_verifications"

    id = uuid_pk()
    user_id = uuid_fk("users.id", ondelete="CASCADE")
    token_hash = db.Column(db.String(64), nullable=False, unique=True)
    expires_at = ts_col(default=False)
    used_at = ts_col(nullable=True, default=False)
    created_at = ts_col()
