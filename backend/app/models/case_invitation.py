"""Invitations of investigators to join a case."""
from __future__ import annotations

from ..extensions import db
from .base import iso, sid, ts_col, uuid_fk, uuid_pk

INVITATION_STATUSES = ("pending", "accepted", "rejected", "revoked", "expired")


class CaseInvitation(db.Model):
    __tablename__ = "case_invitations"

    id = uuid_pk()
    case_id = uuid_fk("cases.id", ondelete="CASCADE")
    invitee_id = uuid_fk("users.id")
    invited_by = uuid_fk("users.id")
    role = db.Column(db.String(20), nullable=False)
    message = db.Column(db.String(500), nullable=True)
    status = db.Column(db.String(16), nullable=False, default="pending", server_default="pending")
    expires_at = ts_col(default=False)
    responded_at = ts_col(nullable=True, default=False)
    created_at = ts_col()

    case = db.relationship("Case", lazy="joined")
    invitee = db.relationship("User", foreign_keys=[invitee_id], lazy="joined")
    inviter = db.relationship("User", foreign_keys=[invited_by], lazy="joined")

    __table_args__ = (
        db.CheckConstraint("status in ('pending','accepted','rejected','revoked','expired')",
                           name="ck_case_invitations_status"),
        db.CheckConstraint("role in ('lead','investigator','reviewer','observer')", name="ck_case_invitations_role"),
        db.Index("uq_case_invitations_one_pending", "case_id", "invitee_id", unique=True,
                 postgresql_where=db.text("status = 'pending'")),
    )

    def to_dict(self) -> dict:
        return {
            "id": sid(self.id),
            "case": {"id": sid(self.case_id), "case_number": self.case.case_number, "title": self.case.title},
            "invitee": self.invitee.brief(),
            "invited_by": self.inviter.brief(),
            "role": self.role,
            "message": self.message,
            "status": self.status,
            "expires_at": iso(self.expires_at),
            "responded_at": iso(self.responded_at),
            "created_at": iso(self.created_at),
        }
