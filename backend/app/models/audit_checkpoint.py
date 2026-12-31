"""Ed25519-signed checkpoints over the audit hash chain."""
from __future__ import annotations

from ..extensions import db
from .base import iso, sid, ts_col, uuid_fk


class AuditCheckpoint(db.Model):
    __tablename__ = "audit_checkpoints"

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    last_log_id = db.Column(db.BigInteger, nullable=False, unique=True)
    entries_count = db.Column(db.BigInteger, nullable=False)
    chain_hash = db.Column(db.String(64), nullable=False)
    signature = db.Column(db.Text, nullable=False)
    key_id = db.Column(db.String(64), nullable=False)
    created_by = uuid_fk("users.id", nullable=True)
    created_at = ts_col()

    @staticmethod
    def signing_message(last_log_id: int, entries_count: int, chain_hash: str) -> bytes:
        return f"tracora-audit-checkpoint-v1|{last_log_id}|{entries_count}|{chain_hash}".encode()

    def to_dict(self) -> dict:
        return {
            "id": self.id, "last_log_id": self.last_log_id, "entries_count": self.entries_count,
            "chain_hash": self.chain_hash, "signature": self.signature, "key_id": self.key_id,
            "created_by": sid(self.created_by), "created_at": iso(self.created_at),
        }
