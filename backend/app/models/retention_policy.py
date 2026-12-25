from datetime import datetime, timezone

from app.extensions import db


class RetentionPolicy(db.Model):

    __tablename__ = "retention_policies"

    policy_id = db.Column(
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

    evidence_id = db.Column(
        db.Integer,
        db.ForeignKey("evidence.evidence_id"),
        nullable=True,
        index=True
    )

    policy_name = db.Column(
        db.String(150),
        nullable=False
    )

    retention_period_days = db.Column(
        db.Integer,
        nullable=True
    )

    retain_until = db.Column(
        db.DateTime(timezone=True),
        nullable=True
    )

    legal_hold = db.Column(
        db.Boolean,
        default=False,
        nullable=False
    )

    hold_reason = db.Column(
        db.Text,
        nullable=True
    )

    created_by = db.Column(
        db.Integer,
        db.ForeignKey("users.user_id"),
        nullable=False
    )

    status = db.Column(
        db.String(30),
        default="ACTIVE",
        nullable=False
    )

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    __table_args__ = (
        db.CheckConstraint(
            "case_id IS NOT NULL OR evidence_id IS NOT NULL",
            name="check_retention_policy_target"
        ),
        db.CheckConstraint(
            "NOT (case_id IS NOT NULL AND evidence_id IS NOT NULL)",
            name="check_retention_policy_scope"
        ),
        db.CheckConstraint(
            "retention_period_days IS NULL OR retention_period_days >= 0",
            name="check_retention_period"
        ),
        db.CheckConstraint(
            "length(trim(policy_name)) > 0",
            name="check_retention_policy_name"
        ),
        db.CheckConstraint(
            "status IN ('ACTIVE', 'INACTIVE')",
            name="check_retention_policy_status"
        ),
        db.CheckConstraint(
            "legal_hold = FALSE OR hold_reason IS NOT NULL",
            name="check_legal_hold_reason"
        ),
    )

    def __repr__(self):
        return f"<RetentionPolicy {self.policy_id}>"