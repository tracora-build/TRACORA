from datetime import datetime, timezone

from app.extensions import db


class AuditLog(db.Model):

    __tablename__ = "audit_logs"

    log_id = db.Column(
        db.BigInteger,
        primary_key=True,
        autoincrement=True
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.user_id"),
        nullable=True,
        index=True
    )

    case_id = db.Column(
        db.Integer,
        db.ForeignKey("cases.case_id"),
        nullable=True,
        index=True
    )

    evidence_id = db.Column(
        db.Integer,
        db.ForeignKey("evidence.evidence_id"),
        nullable=True,
        index=True
    )

    action = db.Column(
        db.String(100),
        nullable=False
    )

    description = db.Column(
        db.Text,
        nullable=True
    )

    result = db.Column(
        db.String(30),
        nullable=False,
        default="SUCCESS"
    )

    ip_address = db.Column(
        db.String(45),
        nullable=True
    )

    previous_hash = db.Column(
        db.String(64),
        nullable=True
    )

    current_hash = db.Column(
        db.String(64),
        nullable=False
    )

    timestamp = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True
    )

    details = db.Column(
        db.JSON,
        nullable=True
    )

    __table_args__ = (
        db.CheckConstraint(
            "length(trim(action)) > 0",
            name="check_audit_action"
        ),
        db.CheckConstraint(
            "length(current_hash) = 64",
            name="check_audit_current_hash"
        ),
        db.CheckConstraint(
            "previous_hash IS NULL OR length(previous_hash) = 64",
            name="check_audit_previous_hash"
        ),
        db.CheckConstraint(
            "result IN ('SUCCESS', 'FAILURE')",
            name="check_audit_result"
        ),
    )

    def __repr__(self):
        return f"<AuditLog {self.log_id}: {self.action}>"