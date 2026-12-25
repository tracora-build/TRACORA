from datetime import datetime, timezone

from app.extensions import db


class EvidenceRelationship(db.Model):

    __tablename__ = "evidence_relationships"

    relationship_id = db.Column(
        db.Integer,
        primary_key=True,
        autoincrement=True
    )

    source_evidence_id = db.Column(
        db.Integer,
        db.ForeignKey("evidence.evidence_id"),
        nullable=False,
        index=True
    )

    target_evidence_id = db.Column(
        db.Integer,
        db.ForeignKey("evidence.evidence_id"),
        nullable=False,
        index=True
    )

    relationship_type = db.Column(
        db.String(50),
        nullable=False
    )

    description = db.Column(
        db.Text,
        nullable=True
    )

    created_by = db.Column(
        db.Integer,
        db.ForeignKey("users.user_id"),
        nullable=False
    )

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    __table_args__ = (
        db.CheckConstraint(
            "source_evidence_id != target_evidence_id",
            name="ck_different_evidence_records"
        ),
        db.CheckConstraint(
            "length(trim(relationship_type)) > 0",
            name="check_relationship_type"
        ),
        db.UniqueConstraint(
            "source_evidence_id",
            "target_evidence_id",
            "relationship_type",
            name="uq_evidence_relationship"
        ),
    )

    def __repr__(self):
        return f"<EvidenceRelationship {self.relationship_id}>"