"""Migration round-trip (separate scratch database) and operational CLI commands."""
import os
import uuid

import psycopg2
import pytest
from conftest import BACKEND_DIR, PASSWORD, TEST_URL


def test_migrations_upgrade_downgrade_upgrade_on_scratch_database(monkeypatch):
    from flask_migrate import downgrade, upgrade
    from sqlalchemy import inspect

    from app import create_app
    from app.extensions import db
    name = f"tracora_migration_{uuid.uuid4().hex[:8]}_test"
    admin_url = TEST_URL.rsplit("/", 1)[0] + "/postgres"
    conn = psycopg2.connect(admin_url)
    conn.autocommit = True
    conn.cursor().execute(f'CREATE DATABASE "{name}"')
    try:
        monkeypatch.setenv("TEST_DATABASE_URL", TEST_URL.rsplit("/", 1)[0] + "/" + name)
        scratch = create_app("testing")
        directory = os.path.join(BACKEND_DIR, "migrations")
        with scratch.app_context():
            upgrade(directory=directory)
            tables = set(inspect(db.engine).get_table_names())
            assert {"users", "roles", "permissions", "cases", "case_memberships", "case_invitations", "evidence",
                    "evidence_metadata", "chain_of_custody", "evidence_transfers", "mfa_credentials",
                    "mfa_recovery_codes", "user_sessions", "email_verifications", "password_resets", "audit_logs",
                    "audit_checkpoints", "investigator_profiles", "storage_objects"} <= tables
            from app.db_security import check_controls
            assert all(check_controls().values())
            downgrade(directory=directory, revision="0001")
            assert not any(check_controls().values())
            downgrade(directory=directory, revision="base")
            assert "users" not in set(inspect(db.engine).get_table_names())
            upgrade(directory=directory)
            assert all(check_controls().values())
            db.session.remove()
            db.engine.dispose()
    finally:
        with conn.cursor() as cur:
            cur.execute("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname=%s", (name,))
            cur.execute(f'DROP DATABASE IF EXISTS "{name}"')
        conn.close()


def test_seed_is_idempotent(app):
    from app.models import Permission, Role, seed_rbac
    with app.app_context():
        before = (Role.query.count(), Permission.query.count())
        seed_rbac()
        assert (Role.query.count(), Permission.query.count()) == before


def test_cli_create_admin_and_checks(app, monkeypatch):
    runner = app.test_cli_runner()
    email = f"root.{uuid.uuid4().hex[:6]}@example.test"
    monkeypatch.setenv("TRACORA_ADMIN_PASSWORD", PASSWORD)
    result = runner.invoke(args=["create-admin", "--email", email, "--name", "Root Admin"])
    assert result.exit_code == 0 and email in result.output
    again = runner.invoke(args=["create-admin", "--email", email, "--name", "Root Admin"])
    assert again.exit_code != 0 and "already exists" in again.output
    assert app.test_client().post("/api/v1/auth/login", json={"email": email, "password": PASSWORD}).status_code == 200

    result = runner.invoke(args=["audit-checkpoint"])
    assert result.exit_code == 0 and "chain_hash" in result.output
    result = runner.invoke(args=["audit-verify"])
    assert result.exit_code == 0 and '"valid": true' in result.output
    result = runner.invoke(args=["check-security"])
    assert result.exit_code == 0 and "trg_audit_logs_immutable" in result.output
    result = runner.invoke(args=["cleanup-orphans"])
    assert result.exit_code == 0 and "examined" in result.output
    result = runner.invoke(args=["purge-expired"])
    assert result.exit_code == 0


def test_cli_rejects_weak_admin_password(app, monkeypatch):
    monkeypatch.setenv("TRACORA_ADMIN_PASSWORD", "weak")
    result = app.test_cli_runner().invoke(args=["create-admin", "--email", "w@example.test", "--name", "Weak Admin"])
    assert result.exit_code != 0


def test_unique_and_foreign_key_constraints(app, investigator):
    from sqlalchemy.exc import IntegrityError

    from app.extensions import db
    from app.models import CaseMembership, User
    with app.app_context():
        dup = User(email=investigator.email, full_name="Dup", password_hash="x", role_id=1)
        db.session.add(dup)
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()
        db.session.add(CaseMembership(case_id=uuid.uuid4(), user_id=investigator.id, role="lead"))
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()
