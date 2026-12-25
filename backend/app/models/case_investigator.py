from datetime import datetime, timezone

from app.extensions import db


class CaseInvestigator(db.Model):

    __tablename__ = "case_investigators"

    membership_id = db.Column(
        db.Integer,
        primary_key=True,
        autoincrement=True
    )

    case_id = db.Column(
        db.Integer,
        db.ForeignKey("cases.case_id"),
        nullable=False
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.user_id"),
        nullable=False
    )

    role = db.Column(
        db.String(30),
        nullable=False,
        default="INVESTIGATOR"
    )

    joined_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    invitation_status = db.Column(
        db.String(30),
        nullable=False,
        default="PENDING"
    )

    __table_args__ = (
    db.UniqueConstraint(
        "case_id",
        "user_id",
        name="uq_case_investigator"
    ),
    db.CheckConstraint(
        "invitation_status IN ('PENDING', 'ACCEPTED', 'REJECTED')",
        name="check_invitation_status"
    ),
    db.CheckConstraint(
        "role IN ('INVESTIGATOR', 'LEAD_INVESTIGATOR')",
        name="check_case_investigator_role"
    ),
)

    def __repr__(self):
        return (
            f"<CaseInvestigator "
            f"case={self.case_id} user={self.user_id}>"
        )