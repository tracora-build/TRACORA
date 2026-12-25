from datetime import datetime, timezone

from app.extensions import db


class Report(db.Model):

    __tablename__ = "reports"

    report_id = db.Column(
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

    generated_by = db.Column(
        db.Integer,
        db.ForeignKey("users.user_id"),
        nullable=False,
        index=True
    )

    report_title = db.Column(
        db.String(150),
        nullable=False
    )

    report_type = db.Column(
        db.String(50),
        nullable=False
    )

    file_path = db.Column(
        db.String(500),
        nullable=True
    )

    file_format = db.Column(
        db.String(10),
        nullable=False,
        default="PDF"
    )

    report_status = db.Column(
        db.String(20),
        nullable=False,
        default="PENDING"
    )

    generated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=True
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
            "length(trim(report_title)) > 0",
            name="check_report_title"
        ),
        db.CheckConstraint(
            "report_status IN ('PENDING', 'GENERATED', 'FAILED')",
            name="check_report_status"
        ),
    )

    def __repr__(self):
        return f"<Report {self.report_id}: {self.report_title}>"