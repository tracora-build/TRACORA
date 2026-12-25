from datetime import datetime, timezone

from app.extensions import db


class Evidence(db.Model):

    __tablename__ = "evidence"

    evidence_id = db.Column(
        db.Integer,
        primary_key=True,
        autoincrement=True
    )

    case_id = db.Column(
        db.Integer,
        db.ForeignKey("cases.case_id"),
        nullable=False,
        index=True
    )

    owner_id = db.Column(
        db.Integer,
        db.ForeignKey("users.user_id"),
        nullable=False,
        index=True
    )

    evidence_name = db.Column(
        db.String(255),
        nullable=False
    )

    original_filename = db.Column(
        db.String(255),
        nullable=False
    )

    file_extension = db.Column(
        db.String(20),
        nullable=True
    )

    mime_type = db.Column(
        db.String(100),
        nullable=True
    )

    file_size = db.Column(
        db.BigInteger,
        nullable=False
    )

    storage_path = db.Column(
        db.String(500),
        nullable=False
    )

    sha256_hash = db.Column(
        db.String(64),
        nullable=False,
        index=True
    )

    evidence_type = db.Column(
        db.String(50),
        nullable=True
    )

    description = db.Column(
        db.Text,
        nullable=True
    )

    collection_source = db.Column(
        db.String(255),
        nullable=True
    )

    collected_at = db.Column(
        db.DateTime(timezone=True),
        nullable=True
    )

    uploaded_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    status = db.Column(
        db.String(30),
        nullable=False,
        default="ACTIVE"
    )

    __table_args__ = (
        db.CheckConstraint(
            "file_size >= 0",
            name="check_evidence_file_size"
        ),
        db.CheckConstraint(
            "length(sha256_hash) = 64",
            name="check_evidence_sha256_length"
        ),
        db.CheckConstraint(
            "length(evidence_name) > 0",
            name="check_evidence_name"
        ),
    )

    def __repr__(self):
        return f"<Evidence {self.evidence_id}: {self.evidence_name}>"