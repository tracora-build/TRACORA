from datetime import datetime, timezone

from app.extensions import db


class Case(db.Model):

    __tablename__ = "cases"

    case_id = db.Column(
        db.Integer,
        primary_key=True,
        autoincrement=True
    )

    case_number = db.Column(
        db.String(50),
        unique=True,
        nullable=False,
        index=True
    )

    title = db.Column(
        db.String(150),
        nullable=False
    )

    description = db.Column(
        db.Text,
        nullable=True
    )

    case_type = db.Column(
        db.String(100),
        nullable=True
    )

    status = db.Column(
        db.String(30),
        nullable=False,
        default="OPEN"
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

    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    __table_args__ = (
        db.CheckConstraint(
            "length(trim(case_number)) > 0",
            name="check_case_number"
        ),
        db.CheckConstraint(
            "length(trim(title)) > 0",
            name="check_case_title"
        ),
    )

    def __repr__(self):
        return f"<Case {self.case_number}>"