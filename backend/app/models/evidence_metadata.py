from datetime import datetime, timezone

from app.extensions import db


class EvidenceMetadata(db.Model):

    __tablename__ = "evidence_metadata"

    metadata_id = db.Column(
        db.Integer,
        primary_key=True,
        autoincrement=True
    )

    evidence_id = db.Column(
        db.Integer,
        db.ForeignKey("evidence.evidence_id"),
        nullable=False,
        unique=True,
        index=True
    )

    file_format = db.Column(
        db.String(50),
        nullable=True
    )

    image_width = db.Column(
        db.Integer,
        nullable=True
    )

    image_height = db.Column(
        db.Integer,
        nullable=True
    )

    camera_make = db.Column(
        db.String(100),
        nullable=True
    )

    camera_model = db.Column(
        db.String(100),
        nullable=True
    )

    software_used = db.Column(
        db.String(150),
        nullable=True
    )

    original_creation_time = db.Column(
        db.DateTime(timezone=True),
        nullable=True
    )

    metadata_json = db.Column(
        db.JSON,
        nullable=True
    )

    extracted_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    __table_args__ = (
        db.CheckConstraint(
            "image_width IS NULL OR image_width >= 0",
            name="check_metadata_image_width"
        ),
        db.CheckConstraint(
            "image_height IS NULL OR image_height >= 0",
            name="check_metadata_image_height"
        ),
    )

    def __repr__(self):
        return f"<EvidenceMetadata {self.metadata_id}>"