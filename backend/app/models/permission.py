"""Permission catalogue (global, role-based capabilities)."""
from __future__ import annotations

from ..extensions import db

PERMISSIONS: dict[str, str] = {
    "users:read": "List and view user accounts.",
    "users:manage": "Activate/deactivate users and change roles.",
    "investigators:read": "Search and view investigator profiles.",
    "investigators:manage": "Edit badge numbers and clearance levels of investigator profiles.",
    "cases:create": "Open new investigations.",
    "cases:read_all": "Read-only oversight of every case (supervision / audit).",
    "cases:assign": "Directly assign investigators to any case.",
    "evidence:acquire": "Acquire evidence (additionally requires a suitable case membership role).",
    "reports:generate": "Generate investigation reports (additionally requires case access).",
    "audit:read": "Read audit log entries.",
    "audit:verify": "Verify audit hash chain and checkpoints.",
    "audit:export": "Export signed audit bundles.",
    "audit:checkpoint": "Create signed audit checkpoints.",
    "dashboard:global": "See organisation-wide dashboard figures.",
}


class Permission(db.Model):
    __tablename__ = "permissions"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(64), nullable=False, unique=True)
    description = db.Column(db.String(255), nullable=False, default="")

    def to_dict(self) -> dict:
        return {"code": self.code, "description": self.description}
