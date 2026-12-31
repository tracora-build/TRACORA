"""Investigator profile (1:1 extension of a user)."""
from __future__ import annotations

from ..extensions import db
from .base import iso, sid, ts_col, utcnow, uuid_fk, uuid_pk

CLEARANCE_LEVELS = ("standard", "elevated", "restricted", "top_secret")


class InvestigatorProfile(db.Model):
    __tablename__ = "investigator_profiles"

    id = uuid_pk()
    user_id = uuid_fk("users.id", ondelete="CASCADE", unique=True)
    badge_number = db.Column(db.String(40), nullable=True, unique=True)
    department = db.Column(db.String(120), nullable=True, index=True)
    specialization = db.Column(db.String(120), nullable=True, index=True)
    phone = db.Column(db.String(40), nullable=True)
    bio = db.Column(db.Text, nullable=True)
    clearance_level = db.Column(db.String(20), nullable=False, default="standard", server_default="standard")
    is_available = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())
    created_at = ts_col()
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow,
                           server_default=db.func.now())

    user = db.relationship("User", back_populates="profile")

    __table_args__ = (
        db.CheckConstraint("clearance_level in ('standard','elevated','restricted','top_secret')",
                           name="ck_investigator_clearance"),
    )

    def to_dict(self) -> dict:
        return {
            "user_id": sid(self.user_id),
            "full_name": self.user.full_name if self.user else None,
            "email": self.user.email if self.user else None,
            "badge_number": self.badge_number,
            "department": self.department,
            "specialization": self.specialization,
            "phone": self.phone,
            "bio": self.bio,
            "clearance_level": self.clearance_level,
            "is_available": self.is_available,
            "updated_at": iso(self.updated_at),
        }
