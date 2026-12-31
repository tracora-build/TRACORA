"""Digital evidence items. Original evidence columns are immutable (DB trigger, see migrations)."""
from __future__ import annotations

from ..extensions import db
from .base import iso, sid, ts_col, utcnow, uuid_fk, uuid_pk

EVIDENCE_STATUSES = ("acquired", "verified", "under_analysis", "quarantined", "integrity_failed",
                     "archived", "released")
SCAN_STATUSES = ("not_scanned", "clean", "infected", "error")

# Allowed manual status transitions (integrity_failed is set only by the verification process).
STATUS_TRANSITIONS: dict[str, set[str]] = {
    "acquired": {"verified", "under_analysis", "quarantined"},
    "verified": {"under_analysis", "quarantined", "archived", "released"},
    "under_analysis": {"verified", "quarantined", "archived"},
    "quarantined": {"acquired", "verified"},
    "integrity_failed": {"quarantined"},
    "archived": set(),
    "released": set(),
}


class Evidence(db.Model):
    __tablename__ = "evidence"

    id = uuid_pk()
    evidence_number = db.Column(db.String(40), nullable=False, unique=True)
    case_id = uuid_fk("cases.id")
    parent_id = uuid_fk("evidence.id", nullable=True)
    title = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text, nullable=False, default="", server_default="")
    original_filename = db.Column(db.String(255), nullable=False)
    stored_filename = db.Column(db.String(255), nullable=False)
    content_type = db.Column(db.String(150), nullable=False)
    size_bytes = db.Column(db.BigInteger, nullable=False)
    sha256 = db.Column(db.String(64), nullable=False)
    storage_bucket = db.Column(db.String(100), nullable=False)
    storage_path = db.Column(db.String(512), nullable=False, unique=True)
    status = db.Column(db.String(24), nullable=False, default="acquired", server_default="acquired", index=True)
    scan_status = db.Column(db.String(16), nullable=False, default="not_scanned", server_default="not_scanned")
    scan_detail = db.Column(db.String(255), nullable=True)
    derivation_note = db.Column(db.Text, nullable=True)
    acquired_by = uuid_fk("users.id")
    current_custodian_id = uuid_fk("users.id")
    acquired_at = ts_col()
    last_verified_at = ts_col(nullable=True, default=False)
    last_verification_ok = db.Column(db.Boolean, nullable=True)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow,
                           server_default=db.func.now())

    acquirer = db.relationship("User", foreign_keys=[acquired_by], lazy="joined")
    custodian = db.relationship("User", foreign_keys=[current_custodian_id], lazy="joined")
    case = db.relationship("Case", lazy="joined")
    metadata_record = db.relationship("EvidenceMetadata", uselist=False, lazy="joined")

    __table_args__ = (
        db.CheckConstraint("size_bytes > 0", name="ck_evidence_size_positive"),
        db.CheckConstraint("sha256 ~ '^[0-9a-f]{64}$'", name="ck_evidence_sha256_format"),
        db.CheckConstraint(
            "status in ('acquired','verified','under_analysis','quarantined','integrity_failed','archived','released')",
            name="ck_evidence_status"),
        db.CheckConstraint("scan_status in ('not_scanned','clean','infected','error')", name="ck_evidence_scan_status"),
        db.CheckConstraint("parent_id IS NULL OR parent_id <> id", name="ck_evidence_not_own_parent"),
        db.Index("uq_evidence_case_sha256_originals", "case_id", "sha256", unique=True,
                 postgresql_where=db.text("parent_id IS NULL")),
    )

    @property
    def is_derivative(self) -> bool:
        return self.parent_id is not None

    def to_dict(self, *, include_storage: bool = False) -> dict:
        meta = self.metadata_record
        data = {
            "id": sid(self.id),
            "evidence_number": self.evidence_number,
            "case_id": sid(self.case_id),
            "parent_id": sid(self.parent_id),
            "is_derivative": self.is_derivative,
            "title": self.title,
            "description": self.description,
            "original_filename": self.original_filename,
            "content_type": self.content_type,
            "size_bytes": self.size_bytes,
            "sha256": self.sha256,
            "status": self.status,
            "scan_status": self.scan_status,
            "derivation_note": self.derivation_note,
            "acquired_by": self.acquirer.brief() if self.acquirer else sid(self.acquired_by),
            "current_custodian": self.custodian.brief() if self.custodian else sid(self.current_custodian_id),
            "acquired_at": iso(self.acquired_at),
            "last_verified_at": iso(self.last_verified_at),
            "last_verification_ok": self.last_verification_ok,
            "metadata": meta.to_dict() if meta else None,
        }
        if include_storage:
            data["storage_bucket"] = self.storage_bucket
            data["storage_path"] = self.storage_path
        return data
