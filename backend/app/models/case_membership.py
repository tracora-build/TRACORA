"""Case membership: the basis of resource-level (anti-IDOR) authorisation."""
from __future__ import annotations

from ..extensions import db
from .base import iso, sid, ts_col, uuid_fk, uuid_pk

CASE_ROLES = ("lead", "investigator", "reviewer", "observer")


class CaseMembership(db.Model):
    __tablename__ = "case_memberships"

    id = uuid_pk()
    case_id = uuid_fk("cases.id", ondelete="CASCADE")
    user_id = uuid_fk("users.id")
    role = db.Column(db.String(20), nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())
    added_by = uuid_fk("users.id", nullable=True)
    joined_at = ts_col()
    removed_at = ts_col(nullable=True, default=False)

    user = db.relationship("User", foreign_keys=[user_id], lazy="joined")

    __table_args__ = (
        db.UniqueConstraint("case_id", "user_id", name="uq_case_memberships_case_user"),
        db.CheckConstraint("role in ('lead','investigator','reviewer','observer')", name="ck_case_memberships_role"),
    )

    def to_dict(self) -> dict:
        return {
            "id": sid(self.id),
            "case_id": sid(self.case_id),
            "user": self.user.brief() if self.user else sid(self.user_id),
            "role": self.role,
            "is_active": self.is_active,
            "joined_at": iso(self.joined_at),
            "removed_at": iso(self.removed_at),
        }
