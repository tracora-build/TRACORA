"""Tracks every object written to the evidence vault so orphans can be detected and cleaned."""
from __future__ import annotations

from ..extensions import db
from .base import ts_col, utcnow, uuid_fk, uuid_pk

STORAGE_STATES = ("pending", "committed", "orphaned", "deleted")


class StorageObject(db.Model):
    __tablename__ = "storage_objects"

    id = uuid_pk()
    bucket = db.Column(db.String(100), nullable=False)
    path = db.Column(db.String(512), nullable=False, unique=True)
    evidence_id = uuid_fk("evidence.id", nullable=True)
    size_bytes = db.Column(db.BigInteger, nullable=False)
    sha256 = db.Column(db.String(64), nullable=False)
    state = db.Column(db.String(12), nullable=False, default="pending", server_default="pending", index=True)
    last_error = db.Column(db.String(255), nullable=True)
    created_at = ts_col()
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow,
                           server_default=db.func.now())

    __table_args__ = (
        db.CheckConstraint("state in ('pending','committed','orphaned','deleted')", name="ck_storage_objects_state"),
    )
