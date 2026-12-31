"""Operational CLI (``flask --app wsgi <command>``)."""
from __future__ import annotations

import json
import os

import click
from flask import Flask
from sqlalchemy import select

from .extensions import db


def register_cli(app: Flask) -> None:
    @app.cli.command("seed-rbac")
    def seed_rbac_command():
        """Create/refresh roles and permissions (idempotent)."""
        from .models import seed_rbac
        seed_rbac()
        click.echo("RBAC seeded.")

    @app.cli.command("create-admin")
    @click.option("--email", required=True)
    @click.option("--name", "full_name", required=True)
    def create_admin(email: str, full_name: str):
        """Create the first administrator. Password from $TRACORA_ADMIN_PASSWORD or an interactive prompt."""
        from .models import Role, User, seed_rbac
        from .services import audit_service
        from .utils.security import hash_password, utcnow, validate_password_strength
        email = email.strip().lower()
        password = os.getenv("TRACORA_ADMIN_PASSWORD") or click.prompt("Password", hide_input=True, confirmation_prompt=True)
        validate_password_strength(password, email=email)
        seed_rbac()
        if db.session.execute(select(User.id).where(User.email == email)).scalar_one_or_none():
            raise click.ClickException("A user with this email already exists.")
        role = db.session.execute(select(Role).where(Role.name == "admin")).scalar_one()
        user = User(email=email, full_name=full_name, password_hash=hash_password(password), role_id=role.id,
                    is_active=True, email_verified=True, password_changed_at=utcnow())
        db.session.add(user)
        db.session.flush()
        audit_service.record("user.admin_bootstrapped", category="system", actor_id=user.id, resource_type="user",
                             resource_id=user.id)
        db.session.commit()
        click.echo(f"Administrator {email} created.")

    @app.cli.command("audit-checkpoint")
    def audit_checkpoint():
        """Sign a checkpoint over the current audit chain head (schedule this, e.g. hourly)."""
        from .services import audit_service
        cp = audit_service.create_checkpoint()
        click.echo(json.dumps(cp.to_dict() if cp else {"message": "audit log empty"}, indent=2))

    @app.cli.command("audit-verify")
    def audit_verify():
        """Verify the audit hash chain and all checkpoints. Exit code 1 on failure."""
        from .services import audit_service
        result = audit_service.verify_chain()
        click.echo(json.dumps(result, indent=2))
        raise SystemExit(0 if result["valid"] else 1)

    @app.cli.command("cleanup-orphans")
    def cleanup_orphans():
        """Delete orphaned / abandoned objects from the evidence vault."""
        from .services import storage_service
        click.echo(json.dumps(storage_service.cleanup_orphans()))

    @app.cli.command("rotate-mfa-keys")
    def rotate_mfa_keys():
        """Re-encrypt all MFA secrets under the primary (first) key in MFA_ENCRYPTION_KEYS."""
        from .services import mfa_service
        click.echo(f"Rotated {mfa_service.rotate_encryption_keys()} credential(s).")

    @app.cli.command("purge-expired")
    def purge_expired():
        """Remove long-expired sessions and one-time tokens."""
        from .services import auth_service
        click.echo(json.dumps(auth_service.purge_expired()))

    @app.cli.command("db-harden")
    @click.option("--app-role", default=None, help="Least-privilege runtime role to grant access to.")
    def db_harden(app_role: str | None):
        """Enable PostgreSQL Row-Level Security policies and least-privilege grants (run as DB owner)."""
        from .db_security import apply_hardening
        for line in apply_hardening(app_role):
            click.echo(f"applied: {line}")
        click.echo("Set RLS_ENABLED=true so the application sends the per-transaction identity.")

    @app.cli.command("check-security")
    def check_security():
        """Report the state of database immutability triggers and bucket privacy."""
        from .db_security import check_controls
        from .services import storage_service
        report = {"db_controls": check_controls()}
        try:
            report["storage_bucket_private"] = storage_service.get_storage().assert_private()
        except Exception as exc:  # noqa: BLE001 - diagnostic command
            report["storage_bucket_private"] = f"error: {type(exc).__name__}"
        click.echo(json.dumps(report, indent=2))
        ok = all(report["db_controls"].values()) and report["storage_bucket_private"] is True
        raise SystemExit(0 if ok else 1)
