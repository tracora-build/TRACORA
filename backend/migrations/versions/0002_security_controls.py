"""database security controls: append-only tables and write-once evidence columns

Revision ID: 0002
Revises: 0001
Create Date: 2026-01-01 00:00:00

These triggers stop *application-level* credentials from rewriting history. A database owner or
superuser can still disable triggers; tamper evidence for that threat comes from the hash chains and
Ed25519-signed checkpoints (see docs/SECURITY.md).
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

IMMUTABLE_TABLES = ("audit_logs", "audit_checkpoints", "chain_of_custody")

PREVENT_MUTATION_FN = """
CREATE OR REPLACE FUNCTION tracora_prevent_mutation() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'TRACORA: table "%" is append-only; % is not permitted', TG_TABLE_NAME, TG_OP
        USING ERRCODE = '42501';
END;
$$;
"""

EVIDENCE_WRITE_ONCE_FN = """
CREATE OR REPLACE FUNCTION tracora_evidence_write_once() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.id IS DISTINCT FROM OLD.id
       OR NEW.case_id IS DISTINCT FROM OLD.case_id
       OR NEW.parent_id IS DISTINCT FROM OLD.parent_id
       OR NEW.evidence_number IS DISTINCT FROM OLD.evidence_number
       OR NEW.original_filename IS DISTINCT FROM OLD.original_filename
       OR NEW.size_bytes IS DISTINCT FROM OLD.size_bytes
       OR NEW.sha256 IS DISTINCT FROM OLD.sha256
       OR NEW.storage_bucket IS DISTINCT FROM OLD.storage_bucket
       OR NEW.storage_path IS DISTINCT FROM OLD.storage_path
       OR NEW.acquired_by IS DISTINCT FROM OLD.acquired_by
       OR NEW.acquired_at IS DISTINCT FROM OLD.acquired_at THEN
        RAISE EXCEPTION 'TRACORA: original evidence attributes are immutable'
            USING ERRCODE = '42501';
    END IF;
    RETURN NEW;
END;
$$;
"""


def upgrade() -> None:
    op.execute(PREVENT_MUTATION_FN)
    for table in IMMUTABLE_TABLES:
        op.execute(f"CREATE TRIGGER trg_{table}_immutable BEFORE UPDATE OR DELETE ON {table} "
                   f"FOR EACH ROW EXECUTE FUNCTION tracora_prevent_mutation()")
        op.execute(f"CREATE TRIGGER trg_{table}_no_truncate BEFORE TRUNCATE ON {table} "
                   f"FOR EACH STATEMENT EXECUTE FUNCTION tracora_prevent_mutation()")
    op.execute(EVIDENCE_WRITE_ONCE_FN)
    op.execute("CREATE TRIGGER trg_evidence_write_once BEFORE UPDATE ON evidence "
               "FOR EACH ROW EXECUTE FUNCTION tracora_evidence_write_once()")
    op.execute("CREATE TRIGGER trg_evidence_no_delete BEFORE DELETE ON evidence "
               "FOR EACH ROW EXECUTE FUNCTION tracora_prevent_mutation()")


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_evidence_no_delete ON evidence")
    op.execute("DROP TRIGGER IF EXISTS trg_evidence_write_once ON evidence")
    op.execute("DROP FUNCTION IF EXISTS tracora_evidence_write_once()")
    for table in IMMUTABLE_TABLES:
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_no_truncate ON {table}")
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_immutable ON {table}")
    op.execute("DROP FUNCTION IF EXISTS tracora_prevent_mutation()")
