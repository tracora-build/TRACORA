"""Roles and the default role -> permission matrix."""
from __future__ import annotations

from ..extensions import db
from .permission import PERMISSIONS, Permission

role_permissions = db.Table(
    "role_permissions",
    db.Column("role_id", db.Integer, db.ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
    db.Column("permission_id", db.Integer, db.ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True),
)

DEFAULT_ROLES: dict[str, dict] = {
    "admin": {
        "description": "Platform administrator: manages accounts and audit. No implicit access to case evidence.",
        "permissions": ["users:read", "users:manage", "investigators:read", "investigators:manage",
                        "audit:read", "audit:verify", "audit:export", "audit:checkpoint", "dashboard:global"],
    },
    "supervisor": {
        "description": "Supervises investigations: read-only oversight of all cases and direct assignments.",
        "permissions": ["users:read", "investigators:read", "investigators:manage", "cases:create",
                        "cases:read_all", "cases:assign", "evidence:acquire", "reports:generate",
                        "dashboard:global"],
    },
    "investigator": {
        "description": "Forensic investigator working on cases they are a member of.",
        "permissions": ["investigators:read", "cases:create", "evidence:acquire", "reports:generate"],
    },
    "auditor": {
        "description": "Independent auditor: read-only oversight of cases, custody and audit trail.",
        "permissions": ["users:read", "investigators:read", "cases:read_all", "reports:generate",
                        "audit:read", "audit:verify", "audit:export", "dashboard:global"],
    },
}
SELF_REGISTRATION_ROLE = "investigator"


class Role(db.Model):
    __tablename__ = "roles"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(32), nullable=False, unique=True)
    description = db.Column(db.String(255), nullable=False, default="")
    permissions = db.relationship("Permission", secondary=role_permissions, lazy="selectin")

    @property
    def permission_codes(self) -> set[str]:
        return {p.code for p in self.permissions}

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "description": self.description,
                "permissions": sorted(self.permission_codes)}


def seed_rbac() -> None:
    """Idempotently create permissions, roles and the role->permission matrix."""
    existing = {p.code: p for p in Permission.query.all()}
    for code, description in PERMISSIONS.items():
        perm = existing.get(code)
        if perm is None:
            perm = Permission(code=code, description=description)
            db.session.add(perm)
            existing[code] = perm
        else:
            perm.description = description
    db.session.flush()
    roles = {r.name: r for r in Role.query.all()}
    for name, spec in DEFAULT_ROLES.items():
        role = roles.get(name) or Role(name=name)
        role.description = spec["description"]
        role.permissions = [existing[c] for c in spec["permissions"]]
        db.session.add(role)
    db.session.commit()
