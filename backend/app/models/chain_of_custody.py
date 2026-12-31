"""Tamper-evident chain of custody (append-only; hash chained per evidence item)."""
from __future__ import annotations

from sqlalchemy.dialects.postgresql import JSONB, UUID

from ..extensions import db
from .base import iso, sid, ts_col, uuid_fk

CUSTODY_ACTIONS = (
    "acquired", "derivative_created", "access_granted", "integrity_verified", "integrity_failed",
    "status_changed", "metadata_updated", "transfer_requested", "transfer_accepted",
    "transfer_rejected", "transfer_cancelled",
)


class ChainOfCustody(db.Model):
    __tablename__ = "chain_of_custody"

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    evidence_id = uuid_fk("evidence.id")
    case_id = uuid_fk("cases.id")
    sequence = db.Column(db.Integer, nullable=False)
    actor_id = uuid_fk("users.id")
    action = db.Column(db.String(32), nullable=False)
    previous_state = db.Column(JSONB, nullable=True)
    new_state = db.Column(JSONB, nullable=True)
    hash_info = db.Column(JSONB, nullable=True)
    transfer_id = db.Column(UUID(as_uuid=True), nullable=True, index=True)
    verification = db.Column(JSONB, nullable=True)
    created_at = ts_col()
    prev_hash = db.Column(db.String(64), nullable=False)
    entry_hash = db.Column(db.String(64), nullable=False, unique=True)

    actor = db.relationship("User", lazy="joined")

    __table_args__ = (
        db.UniqueConstraint("evidence_id", "sequence", name="uq_custody_evidence_sequence"),
        db.CheckConstraint("sequence >= 1", name="ck_custody_sequence_positive"),
        db.CheckConstraint("entry_hash ~ '^[0-9a-f]{64}$' AND prev_hash ~ '^[0-9a-f]{64}$'", name="ck_custody_hash_format"),
        db.CheckConstraint(
            "action in ('acquired','derivative_created','access_granted','integrity_verified','integrity_failed',"
            "'status_changed','metadata_updated','transfer_requested','transfer_accepted','transfer_rejected',"
            "'transfer_cancelled')", name="ck_custody_action"),
        db.Index("ix_custody_evidence_sequence", "evidence_id", "sequence"),
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "evidence_id": sid(self.evidence_id),
            "case_id": sid(self.case_id),
            "sequence": self.sequence,
            "actor": self.actor.brief() if self.actor else sid(self.actor_id),
            "action": self.action,
            "previous_state": self.previous_state,
            "new_state": self.new_state,
            "hash_info": self.hash_info,
            "transfer_id": sid(self.transfer_id),
            "verification": self.verification,
            "timestamp": iso(self.created_at),
            "prev_hash": self.prev_hash,
            "entry_hash": self.entry_hash,
        }
