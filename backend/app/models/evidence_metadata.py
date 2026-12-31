"""Acquisition metadata recorded for each evidence item."""
from __future__ import annotations

from sqlalchemy.dialects.postgresql import JSONB

from ..extensions import db
from .base import iso, sid, ts_col, uuid_fk, uuid_pk


class EvidenceMetadata(db.Model):
    __tablename__ = "evidence_metadata"

    id = uuid_pk()
    evidence_id = uuid_fk("evidence.id", unique=True)
    source_device = db.Column(db.String(255), nullable=True)
    acquisition_method = db.Column(db.String(255), nullable=True)
    acquisition_tool = db.Column(db.String(255), nullable=True)
    tool_version = db.Column(db.String(64), nullable=True)
    collection_location = db.Column(db.String(255), nullable=True)
    collected_at = ts_col(nullable=True, default=False)
    notes = db.Column(db.Text, nullable=True)
    extra = db.Column(JSONB, nullable=False, default=dict, server_default=db.text("'{}'::jsonb"))
    created_at = ts_col()

    def to_dict(self) -> dict:
        return {
            "source_device": self.source_device,
            "acquisition_method": self.acquisition_method,
            "acquisition_tool": self.acquisition_tool,
            "tool_version": self.tool_version,
            "collection_location": self.collection_location,
            "collected_at": iso(self.collected_at),
            "notes": self.notes,
            "extra": self.extra or {},
        }
