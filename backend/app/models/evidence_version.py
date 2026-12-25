from datetime import datetime, timezone

from app.extensions import db


class EvidenceVersion(db.Model):

    __tablename__ = "evidence_versions"

    version_id = db.Column(
        db.Integer,
        primary_key=True,
        autoincrement=True
    )

    evidence_id = db.Column(
        db.Integer,
        db.ForeignKey("evidence.evidence_id"),
        nullable=False,
        index=True
    )

    version_number = db.Column(
        db.Integer,
        nullable=False
    )

    storage_path = db.Column(
        db.String(500),
        nullable=False
    )

    sha256_hash = db.Column(
        db.String(64),
        nullable=False
    )

    file_size = db.Column(
        db.BigInteger,
        nullable=False
    )

    created_by = db.Column(
        db.Integer,
        db.ForeignKey("users.user_id"),
        nullable=False
    )

    version_type = db.Column(
        db.String(30),
        nullable=False,
        default="WORKING_COPY"
    )

    description = db.Column(
        db.Text,
        nullable=True
    )

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    __table_args__ = (
        db.UniqueConstraint(
            "evidence_id",
            "version_number",
            name="uq_evidence_version_number"
        ),
        db.CheckConstraint(
            "version_number > 0",
            name="check_version_number"
        ),
        db.CheckConstraint(
            "file_size >= 0",
            name="check_version_file_size"
        ),
        db.CheckConstraint(
            "length(sha256_hash) = 64",
            name="check_version_sha256_length"
        ),
        db.CheckConstraint(
            "version_type IN ('ORIGINAL', 'WORKING_COPY')",
            name="check_version_type"
        ),
    )

    def __repr__(self):
        return (
            f"<EvidenceVersion "
            f"{self.evidence_id} v{self.version_number}>"
        )