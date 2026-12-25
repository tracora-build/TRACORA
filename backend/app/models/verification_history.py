from datetime import datetime, timezone

from app.extensions import db


class VerificationHistory(db.Model):

    __tablename__ = "verification_history"

    verification_id = db.Column(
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

    verified_by = db.Column(
        db.Integer,
        db.ForeignKey("users.user_id"),
        nullable=False
    )

    original_hash = db.Column(
        db.String(64),
        nullable=False
    )

    calculated_hash = db.Column(
        db.String(64),
        nullable=False
    )

    verification_status = db.Column(
        db.String(30),
        nullable=False
    )

    verification_method = db.Column(
        db.String(50),
        nullable=False,
        default="SHA256"
    )

    verified_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    remarks = db.Column(
        db.Text,
        nullable=True
    )

    __table_args__ = (
        db.CheckConstraint(
            "length(original_hash) = 64",
            name="check_verification_original_hash"
        ),
        db.CheckConstraint(
            "length(calculated_hash) = 64",
            name="check_verification_calculated_hash"
        ),
        db.CheckConstraint(
            "verification_status IN ('MATCH', 'MISMATCH', 'ERROR')",
            name="check_verification_status"
        ),
        db.CheckConstraint(
            "verification_method = 'SHA256'",
            name="check_verification_method"
        ),
    )

    def __repr__(self):
        return f"<VerificationHistory {self.verification_id}>"