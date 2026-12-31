"""User accounts."""
from __future__ import annotations

from ..extensions import db
from .base import iso, sid, ts_col, utcnow, uuid_pk


class User(db.Model):
    __tablename__ = "users"

    id = uuid_pk()
    email = db.Column(db.String(320), nullable=False, unique=True)
    password_hash = db.Column(db.String(255), nullable=False)
    full_name = db.Column(db.String(200), nullable=False)
    role_id = db.Column(db.Integer, db.ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False, index=True)
    is_active = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    email_verified = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    mfa_enabled = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    failed_login_count = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    locked_until = ts_col(nullable=True, default=False)
    last_login_at = ts_col(nullable=True, default=False)
    password_changed_at = ts_col(nullable=True, default=False)
    deactivated_at = ts_col(nullable=True, default=False)
    created_at = ts_col()
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow,
                           server_default=db.func.now())

    role = db.relationship("Role", lazy="joined")
    profile = db.relationship("InvestigatorProfile", back_populates="user", uselist=False, lazy="select")

    __table_args__ = (
        db.CheckConstraint("email = lower(email)", name="ck_users_email_lowercase"),
        db.CheckConstraint("failed_login_count >= 0", name="ck_users_failed_login_nonneg"),
    )

    @property
    def permissions(self) -> set[str]:
        return self.role.permission_codes if self.role else set()

    def has_permission(self, code: str) -> bool:
        return code in self.permissions

    def is_locked(self) -> bool:
        return self.locked_until is not None and self.locked_until > utcnow()

    def to_dict(self, *, include_private: bool = False) -> dict:
        data = {
            "id": sid(self.id),
            "email": self.email,
            "full_name": self.full_name,
            "role": self.role.name if self.role else None,
            "is_active": self.is_active,
            "email_verified": self.email_verified,
            "mfa_enabled": self.mfa_enabled,
            "created_at": iso(self.created_at),
            "last_login_at": iso(self.last_login_at),
        }
        if include_private:
            data["permissions"] = sorted(self.permissions)
        return data

    def brief(self) -> dict:
        return {"id": sid(self.id), "full_name": self.full_name, "email": self.email}
