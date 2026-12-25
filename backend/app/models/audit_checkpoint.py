from datetime import datetime, timezone

from app.extensions import db


class AuditCheckpoint(db.Model):

    __tablename__ = "audit_checkpoints"

    checkpoint_id = db.Column(
        db.Integer,
        primary_key=True,
        autoincrement=True
    )

    case_id = db.Column(
        db.Integer,
        db.ForeignKey("cases.case_id"),
        nullable=True,
        index=True
    )

    first_log_id = db.Column(
        db.BigInteger,
        db.ForeignKey("audit_logs.log_id"),
        nullable=False
    )

    last_log_id = db.Column(
        db.BigInteger,
        db.ForeignKey("audit_logs.log_id"),
        nullable=False
    )

    total_logs = db.Column(
        db.Integer,
        nullable=False
    )

    checkpoint_hash = db.Column(
        db.String(64),
        nullable=False
    )

    previous_checkpoint_hash = db.Column(
        db.String(64),
        nullable=True
    )

    signature = db.Column(
        db.Text,
        nullable=True
    )

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    verification_status = db.Column(
        db.String(30),
        nullable=False,
        default="PENDING"
    )

    __table_args__ = (
        db.CheckConstraint(
            "last_log_id >= first_log_id",
            name="check_audit_log_range"
        ),
        db.CheckConstraint(
            "total_logs > 0",
            name="check_audit_total_logs"
        ),
    )

    def __repr__(self):
        return f"<AuditCheckpoint {self.checkpoint_id}>"