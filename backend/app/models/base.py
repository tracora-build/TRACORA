"""Shared model helpers."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy.dialects.postgresql import UUID

from ..extensions import db


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def uuid_pk():
    return db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def uuid_fk(target: str, *, nullable: bool = False, ondelete: str = "RESTRICT", index: bool = True, unique: bool = False):
    return db.Column(UUID(as_uuid=True), db.ForeignKey(target, ondelete=ondelete), nullable=nullable,
                     index=index, unique=unique)


def ts_col(*, nullable: bool = False, default=True):
    kwargs = {"nullable": nullable}
    if default:
        kwargs["default"] = utcnow
        kwargs["server_default"] = db.func.now()
    return db.Column(db.DateTime(timezone=True), **kwargs)


def iso(value: datetime | None) -> str | None:
    return value.astimezone(timezone.utc).isoformat() if value else None


def sid(value) -> str | None:
    return str(value) if value is not None else None
