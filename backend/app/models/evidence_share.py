from datetime import datetime, timezone

from app.extensions import db


class EvidenceShare(db.Model):

    __tablename__ = "evidence_shares"

    share_id = db.Column(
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

    owner_id = db.Column(
        db.Integer,
        db.ForeignKey("users.user_id"),
        nullable=False
    )

    shared_with_user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.user_id"),
        nullable=False,
        index=True
    )

    can_view = db.Column(
        db.Boolean,
        nullable=False,
        default=True
    )

    can_download = db.Column(
        db.Boolean,
        nullable=False,
        default=False
    )

    granted_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    expires_at = db.Column(
        db.DateTime(timezone=True),
        nullable=True
    )

    revoked_at = db.Column(
        db.DateTime(timezone=True),
        nullable=True
    )

    status = db.Column(
        db.String(30),
        nullable=False,
        default="ACTIVE"
    )

    __table_args__ = (
        db.UniqueConstraint(
            "evidence_id",
            "shared_with_user_id",
            name="unique_evidence_share"
        ),
        db.CheckConstraint(
            "owner_id != shared_with_user_id",
            name="check_share_different_users"
        ),
        db.CheckConstraint(
            "can_download = FALSE OR can_view = TRUE",
            name="check_download_requires_view"
        ),
        db.CheckConstraint(
            "status IN ('ACTIVE', 'REVOKED', 'EXPIRED')",
            name="check_evidence_share_status"
        ),
        db.CheckConstraint(
            "expires_at IS NULL OR expires_at > granted_at",
            name="check_share_expiry"
        ),
    )

    def __repr__(self):
        return f"<EvidenceShare {self.share_id}>"