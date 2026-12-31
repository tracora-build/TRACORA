"""Password reset tokens (stored hashed, single use, short lived)."""
from __future__ import annotations

from ..extensions import db
from .base import ts_col, uuid_fk, uuid_pk


class PasswordReset(db.Model):
    __tablename__ = "password_resets"

    id = uuid_pk()
    user_id = uuid_fk("users.id", ondelete="CASCADE")
    token_hash = db.Column(db.String(64), nullable=False, unique=True)
    expires_at = ts_col(default=False)
    used_at = ts_col(nullable=True, default=False)
    requested_ip = db.Column(db.String(64), nullable=True)
    created_at = ts_col()
