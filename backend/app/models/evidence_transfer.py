"""Investigator-to-investigator evidence custody transfers."""
from __future__ import annotations

from ..extensions import db
from .base import iso, sid, ts_col, uuid_fk, uuid_pk

TRANSFER_STATUSES = ("pending", "accepted", "rejected", "cancelled", "expired")
TRANSFER_KINDS = ("push", "pull")  # push: custodian offers; pull: member requests


class EvidenceTransfer(db.Model):
    __tablename__ = "evidence_transfers"

    id = uuid_pk()
    evidence_id = uuid_fk("evidence.id")
    case_id = uuid_fk("cases.id")
    from_user_id = uuid_fk("users.id")
    to_user_id = uuid_fk("users.id")
    initiated_by = uuid_fk("users.id")
    kind = db.Column(db.String(8), nullable=False, default="push", server_default="push")
    status = db.Column(db.String(12), nullable=False, default="pending", server_default="pending", index=True)
    reason = db.Column(db.String(1000), nullable=False)
    response_note = db.Column(db.String(1000), nullable=True)
    expires_at = ts_col(default=False)
    responded_by = uuid_fk("users.id", nullable=True)
    responded_at = ts_col(nullable=True, default=False)
    created_at = ts_col()

    evidence = db.relationship("Evidence", lazy="joined")
    from_user = db.relationship("User", foreign_keys=[from_user_id], lazy="joined")
    to_user = db.relationship("User", foreign_keys=[to_user_id], lazy="joined")

    __table_args__ = (
        db.CheckConstraint("from_user_id <> to_user_id", name="ck_transfers_distinct_users"),
        db.CheckConstraint("status in ('pending','accepted','rejected','cancelled','expired')", name="ck_transfers_status"),
        db.CheckConstraint("kind in ('push','pull')", name="ck_transfers_kind"),
        db.Index("uq_transfers_one_pending_per_evidence", "evidence_id", unique=True,
                 postgresql_where=db.text("status = 'pending'")),
    )

    @property
    def responder_id(self):
        """Who must answer: the receiver of a push, the current custodian for a pull."""
        return self.to_user_id if self.kind == "push" else self.from_user_id

    def to_dict(self) -> dict:
        return {
            "id": sid(self.id),
            "evidence_id": sid(self.evidence_id),
            "evidence_number": self.evidence.evidence_number if self.evidence else None,
            "case_id": sid(self.case_id),
            "from_user": self.from_user.brief(),
            "to_user": self.to_user.brief(),
            "initiated_by": sid(self.initiated_by),
            "responder_id": sid(self.responder_id),
            "kind": self.kind,
            "status": self.status,
            "reason": self.reason,
            "response_note": self.response_note,
            "expires_at": iso(self.expires_at),
            "responded_at": iso(self.responded_at),
            "created_at": iso(self.created_at),
        }
