from datetime import datetime, timezone

from app.extensions import db


class MFACredential(db.Model):

    __tablename__ = "mfa_credentials"

    mfa_id = db.Column(
        db.Integer,
        primary_key=True,
        autoincrement=True
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.user_id"),
        nullable=False,
        unique=True
    )

    secret_encrypted = db.Column(
        db.Text,
        nullable=False
    )

    is_enabled = db.Column(
        db.Boolean,
        nullable=False,
        default=False
    )

    failed_attempts = db.Column(
        db.Integer,
        nullable=False,
        default=0
    )

    locked_until = db.Column(
        db.DateTime(timezone=True),
        nullable=True
    )

    recovery_codes = db.Column(
        db.JSON,
        nullable=False,
        default=list
    )

    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc)
    )

    enabled_at = db.Column(
        db.DateTime(timezone=True),
        nullable=True
    )

    last_verified_at = db.Column(
        db.DateTime(timezone=True),
        nullable=True
    )

    __table_args__ = (
        db.CheckConstraint(
            "failed_attempts >= 0",
            name="check_mfa_failed_attempts"
        ),
    )

    def __repr__(self):
        return f"<MFACredential user={self.user_id}>"