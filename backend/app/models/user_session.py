"""Server-side session records backing JWT access/refresh token pairs."""
from __future__ import annotations

from ..extensions import db
from .base import iso, sid, ts_col, utcnow, uuid_fk, uuid_pk


class UserSession(db.Model):
    __tablename__ = "user_sessions"

    id = uuid_pk()
    user_id = uuid_fk("users.id", ondelete="CASCADE")
    refresh_jti_hash = db.Column(db.String(64), nullable=False)
    rotation_count = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    ip_address = db.Column(db.String(64), nullable=True)
    user_agent = db.Column(db.String(255), nullable=True)
    mfa_verified = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    step_up_at = ts_col(nullable=True, default=False)
    created_at = ts_col()
    last_used_at = ts_col()
    expires_at = ts_col(default=False)
    revoked_at = ts_col(nullable=True, default=False)
    revoked_reason = db.Column(db.String(64), nullable=True)

    __table_args__ = (db.Index("ix_user_sessions_user_active", "user_id", "revoked_at"),)

    @property
    def is_valid(self) -> bool:
        return self.revoked_at is None and self.expires_at > utcnow()

    def to_dict(self, current_id=None) -> dict:
        return {
            "id": sid(self.id),
            "ip_address": self.ip_address,
            "user_agent": self.user_agent,
            "mfa_verified": self.mfa_verified,
            "created_at": iso(self.created_at),
            "last_used_at": iso(self.last_used_at),
            "expires_at": iso(self.expires_at),
            "revoked_at": iso(self.revoked_at),
            "current": current_id is not None and self.id == current_id,
        }
