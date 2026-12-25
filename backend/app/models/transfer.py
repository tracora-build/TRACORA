from datetime import datetime, timezone

from app.extensions import db


class Transfer(db.Model):

    __tablename__ = "transfers"

    transfer_id = db.Column(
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

    case_id = db.Column(
        db.Integer,
        db.ForeignKey("cases.case_id"),
        nullable=False
    )

    sender_id = db.Column(
        db.Integer,
        db.ForeignKey("users.user_id"),
        nullable=False
    )

    receiver_id = db.Column(
        db.Integer,
        db.ForeignKey("users.user_id"),
        nullable=False
    )

    source_storage_path = db.Column(
        db.String(500),
        nullable=False
    )

    destination_storage_path = db.Column(
        db.String(500),
        nullable=True
    )

    original_hash = db.Column(
        db.String(64),
        nullable=False
    )

    received_hash = db.Column(
        db.String(64),
        nullable=True
    )

    transfer_status = db.Column(
        db.String(30),
        nullable=False,
        default="PENDING"
    )

    requested_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    received_at = db.Column(
        db.DateTime(timezone=True),
        nullable=True
    )

    receipt_verified = db.Column(
        db.Boolean,
        nullable=False,
        default=False
    )

    notes = db.Column(
        db.Text,
        nullable=True
    )

    __table_args__ = (
        db.CheckConstraint(
            "sender_id != receiver_id",
            name="check_transfer_different_users"
        ),
        db.CheckConstraint(
            "received_hash IS NULL OR length(received_hash) = 64",
            name="check_transfer_received_hash_length"
        ),
    )

    def __repr__(self):
        return f"<Transfer {self.transfer_id}>"