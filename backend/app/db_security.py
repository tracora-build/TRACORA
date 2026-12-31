"""Database-level security controls.

* Immutability triggers (append-only ``audit_logs``, ``audit_checkpoints``, ``chain_of_custody``;
  write-once evidence columns). They are created by the Alembic migration
  ``0002_security_controls`` and verified at runtime by :func:`check_controls`.
* Optional PostgreSQL Row-Level Security (``flask db-harden``) enforcing case membership at the
  database layer, driven by per-transaction settings (``app.user_id``/``app.global_read``).
* Least-privilege application role (``flask db-harden --app-role``).

LIMITATION (documented in docs/SECURITY.md): the database owner / superuser can disable triggers or
bypass RLS. These controls defend against application bugs and ordinary application credentials,
not against a malicious DBA. Hash chains + signed checkpoints make such tampering *detectable*.
"""
from __future__ import annotations

import logging
import re

from flask import current_app, g, has_app_context
from sqlalchemy import event, text
from sqlalchemy.orm import Session

from .extensions import db

logger = logging.getLogger("tracora.db_security")

IMMUTABLE_TABLES = ("audit_logs", "audit_checkpoints", "chain_of_custody")
EVIDENCE_WRITE_ONCE_COLUMNS = ("case_id", "parent_id", "original_filename", "size_bytes", "sha256",
                               "storage_bucket", "storage_path", "evidence_number", "acquired_by", "acquired_at")

RLS_TABLES = {  # table -> case column
    "evidence": "case_id",
    "evidence_metadata": None,  # joined through evidence
    "chain_of_custody": "case_id",
    "evidence_transfers": "case_id",
}

RLS_FUNCTIONS_SQL = """
CREATE OR REPLACE FUNCTION tracora_is_case_member(p_case_id uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT EXISTS (SELECT 1 FROM case_memberships m
                 WHERE m.case_id = p_case_id AND m.is_active
                   AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
$$;
CREATE OR REPLACE FUNCTION tracora_can_read_case(p_case_id uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT COALESCE(current_setting('app.global_read', true), 'off') = 'on' OR tracora_is_case_member(p_case_id)
$$;
CREATE OR REPLACE FUNCTION tracora_evidence_case(p_evidence_id uuid) RETURNS uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT case_id FROM evidence WHERE id = p_evidence_id
$$;
"""

_IDENT = re.compile(r"^[a-z_][a-z0-9_]*$")


def _rls_statements() -> list[str]:
    stmts = [RLS_FUNCTIONS_SQL]
    for table, col in RLS_TABLES.items():
        expr_read = f"tracora_can_read_case({col})" if col else "tracora_can_read_case(tracora_evidence_case(evidence_id))"
        expr_write = f"tracora_is_case_member({col})" if col else "tracora_is_case_member(tracora_evidence_case(evidence_id))"
        stmts += [
            f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY",
            f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY",
            f"DROP POLICY IF EXISTS {table}_select ON {table}",
            f"DROP POLICY IF EXISTS {table}_insert ON {table}",
            f"DROP POLICY IF EXISTS {table}_update ON {table}",
            f"CREATE POLICY {table}_select ON {table} FOR SELECT USING ({expr_read})",
            f"CREATE POLICY {table}_insert ON {table} FOR INSERT WITH CHECK ({expr_write})",
            f"CREATE POLICY {table}_update ON {table} FOR UPDATE USING ({expr_write}) WITH CHECK ({expr_write})",
        ]
    return stmts


def apply_hardening(app_role: str | None = None) -> list[str]:
    """Enable RLS and (optionally) grant a least-privilege application role. Run as the DB owner."""
    executed: list[str] = []
    for stmt in _rls_statements():
        db.session.execute(text(stmt))
        executed.append(stmt.split("\n")[0][:80])
    if app_role:
        if not _IDENT.match(app_role):
            raise ValueError("Invalid role name.")
        db.session.execute(text(f"GRANT USAGE ON SCHEMA public TO {app_role}"))
        db.session.execute(text(f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {app_role}"))
        db.session.execute(text(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {app_role}"))
        for table in IMMUTABLE_TABLES:
            db.session.execute(text(f"REVOKE UPDATE, DELETE, TRUNCATE ON {table} FROM {app_role}"))
        db.session.execute(text(f"REVOKE DELETE, TRUNCATE ON evidence, evidence_metadata, evidence_transfers FROM {app_role}"))
        db.session.execute(text(f"REVOKE CREATE ON SCHEMA public FROM {app_role}"))
        executed.append(f"grants for role {app_role}")
    db.session.commit()
    return executed


def check_controls() -> dict[str, bool]:
    """Return which immutability triggers are present (used by CLI/health diagnostics)."""
    rows = db.session.execute(text(
        "SELECT event_object_table, trigger_name FROM information_schema.triggers WHERE trigger_schema='public'"
    )).all()
    present = {f"{t}.{n}" for t, n in rows}
    expected = {f"{t}.trg_{t}_immutable" for t in IMMUTABLE_TABLES} | {"evidence.trg_evidence_write_once"}
    return {name: name in present for name in sorted(expected)}


# ---------------------------------------------------------------- RLS session context
def set_rls_context(user_id, global_read: bool) -> None:
    g.rls_user_id = str(user_id) if user_id else ""
    g.rls_global_read = bool(global_read)
    if has_app_context() and current_app.config.get("RLS_ENABLED"):
        _apply_context(db.session.connection())


def _apply_context(connection) -> None:
    connection.execute(
        text("SELECT set_config('app.user_id', :u, true), set_config('app.global_read', :gr, true)"),
        {"u": getattr(g, "rls_user_id", ""), "gr": "on" if getattr(g, "rls_global_read", False) else "off"},
    )


_registered = False


def register_session_events() -> None:
    """Make every new transaction carry the caller's identity for RLS policies."""
    global _registered
    if _registered:
        return

    @event.listens_for(Session, "after_begin")
    def _after_begin(session, transaction, connection):  # noqa: ANN001
        if has_app_context() and current_app.config.get("RLS_ENABLED"):
            _apply_context(connection)

    _registered = True
