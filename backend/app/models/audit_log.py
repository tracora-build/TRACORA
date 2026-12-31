"""Append-only, hash-chained audit log (UPDATE/DELETE/TRUNCATE blocked by DB triggers)."""
from __future__ import annotations

from sqlalchemy.dialects.postgresql import JSONB, UUID

from ..extensions import db
from .base import iso, sid, ts_col, uuid_fk

AUDIT_CATEGORIES = ("authentication", "security", "case", "evidence", "custody", "investigator", "user",
                    "audit", "report", "system")


class AuditLog(db.Model):
    __tablename__ = "audit_logs"

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    event_type = db.Column(db.String(64), nullable=False, index=True)
    category = db.Column(db.String(24), nullable=False, index=True)
    outcome = db.Column(db.String(12), nullable=False, default="success", server_default="success")
    actor_id = uuid_fk("users.id", nullable=True)
    ip_address = db.Column(db.String(64), nullable=True)
    user_agent = db.Column(db.String(255), nullable=True)
    request_id = db.Column(db.String(64), nullable=True)
    resource_type = db.Column(db.String(32), nullable=True)
    resource_id = db.Column(db.String(64), nullable=True)
    case_id = db.Column(UUID(as_uuid=True), nullable=True, index=True)
    details = db.Column(JSONB, nullable=False, default=dict, server_default=db.text("'{}'::jsonb"))
    created_at = ts_col(default=False)
    prev_hash = db.Column(db.String(64), nullable=False)
    entry_hash = db.Column(db.String(64), nullable=False, unique=True)

    __table_args__ = (
        db.CheckConstraint("outcome in ('success','failure','denied')", name="ck_audit_outcome"),
        db.CheckConstraint("entry_hash ~ '^[0-9a-f]{64}$' AND prev_hash ~ '^[0-9a-f]{64}$'", name="ck_audit_hash_format"),
        db.Index("ix_audit_actor_created", "actor_id", "created_at"),
        db.Index("ix_audit_created", "created_at"),
    )

    def hash_payload(self) -> dict:
        """Exactly the fields covered by ``entry_hash`` (also used by the offline verifier script)."""
        return {
            "event_type": self.event_type, "category": self.category, "outcome": self.outcome,
            "actor_id": sid(self.actor_id), "ip_address": self.ip_address, "user_agent": self.user_agent,
            "request_id": self.request_id, "resource_type": self.resource_type, "resource_id": self.resource_id,
            "case_id": sid(self.case_id), "details": self.details, "created_at": iso_canonical(self.created_at),
        }

    def to_dict(self) -> dict:
        data = self.hash_payload()
        data.update({"id": self.id, "prev_hash": self.prev_hash, "entry_hash": self.entry_hash})
        return data


def iso_canonical(value):
    from ..utils.hashing import format_timestamp
    return format_timestamp(value)


__all__ = ["AuditLog", "AUDIT_CATEGORIES", "iso"]
