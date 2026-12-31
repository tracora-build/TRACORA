"""Investigation cases."""
from __future__ import annotations

from ..extensions import db
from .base import iso, sid, ts_col, utcnow, uuid_fk, uuid_pk

CASE_STATUSES = ("open", "under_review", "closed", "archived")
CASE_PRIORITIES = ("low", "medium", "high", "critical")


class Case(db.Model):
    __tablename__ = "cases"

    id = uuid_pk()
    case_number = db.Column(db.String(32), nullable=False, unique=True)
    title = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text, nullable=False, default="", server_default="")
    status = db.Column(db.String(20), nullable=False, default="open", server_default="open", index=True)
    priority = db.Column(db.String(16), nullable=False, default="medium", server_default="medium", index=True)
    created_by = uuid_fk("users.id")
    closed_by = uuid_fk("users.id", nullable=True)
    closed_at = ts_col(nullable=True, default=False)
    close_reason = db.Column(db.Text, nullable=True)
    archived_at = ts_col(nullable=True, default=False)
    created_at = ts_col()
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow,
                           server_default=db.func.now())

    creator = db.relationship("User", foreign_keys=[created_by], lazy="joined")

    __table_args__ = (
        db.CheckConstraint("status in ('open','under_review','closed','archived')", name="ck_cases_status"),
        db.CheckConstraint("priority in ('low','medium','high','critical')", name="ck_cases_priority"),
        db.CheckConstraint("(status <> 'closed') OR (closed_at IS NOT NULL)", name="ck_cases_closed_has_timestamp"),
    )

    @property
    def is_writable(self) -> bool:
        return self.status in ("open", "under_review")

    def to_dict(self) -> dict:
        return {
            "id": sid(self.id),
            "case_number": self.case_number,
            "title": self.title,
            "description": self.description,
            "status": self.status,
            "priority": self.priority,
            "created_by": self.creator.brief() if self.creator else sid(self.created_by),
            "closed_at": iso(self.closed_at),
            "close_reason": self.close_reason,
            "archived_at": iso(self.archived_at),
            "created_at": iso(self.created_at),
            "updated_at": iso(self.updated_at),
        }
