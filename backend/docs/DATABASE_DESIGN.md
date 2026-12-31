# TRACORA Database Design

PostgreSQL 14+ (developed/tested on 16-compatible features). All timestamps are `timestamptz` (UTC). Primary keys are UUIDv4 except
append-only logs (`bigserial`) and the RBAC catalogue (`serial`). Schema is created exclusively by Alembic migrations
(`migrations/versions/0001_initial_schema.py`, `0002_security_controls.py`); `create_all()` is never used.

## Entity-relationship diagram

```mermaid
erDiagram
    ROLES ||--o{ USERS : has
    ROLES }o--o{ PERMISSIONS : role_permissions
    USERS ||--o| INVESTIGATOR_PROFILES : extends
    USERS ||--o| MFA_CREDENTIALS : has
    USERS ||--o{ MFA_RECOVERY_CODES : owns
    USERS ||--o{ USER_SESSIONS : opens
    USERS ||--o{ EMAIL_VERIFICATIONS : receives
    USERS ||--o{ PASSWORD_RESETS : requests
    USERS ||--o{ CASES : creates
    CASES ||--o{ CASE_MEMBERSHIPS : has
    USERS ||--o{ CASE_MEMBERSHIPS : joins
    CASES ||--o{ CASE_INVITATIONS : issues
    CASES ||--o{ EVIDENCE : contains
    EVIDENCE ||--o| EVIDENCE : derivative_of
    EVIDENCE ||--|| EVIDENCE_METADATA : described_by
    EVIDENCE ||--o{ CHAIN_OF_CUSTODY : recorded_in
    EVIDENCE ||--o{ EVIDENCE_TRANSFERS : subject_of
    EVIDENCE ||--o{ STORAGE_OBJECTS : stored_as
    USERS ||--o{ AUDIT_LOGS : acts
    AUDIT_LOGS }o--o| AUDIT_CHECKPOINTS : covered_by
```

## Tables

| Table | Purpose | Notable constraints / indexes |
|---|---|---|
| `roles`, `permissions`, `role_permissions` | RBAC catalogue (seeded by `flask seed-rbac`) | unique names/codes; cascade on the link table |
| `users` | accounts | unique + `email = lower(email)` check; `failed_login_count >= 0`; FK role `RESTRICT` (users are never deleted, only deactivated) |
| `investigator_profiles` | 1:1 profile | unique `user_id`, unique `badge_number`, clearance check, indexes on department/specialization |
| `cases` | investigations | unique `case_number`; status/priority checks; `closed ⇒ closed_at NOT NULL` |
| `case_memberships` | resource-level authorisation | unique `(case_id,user_id)`; role check; soft removal (`is_active`) keeps history |
| `case_invitations` | invitations | **partial unique** `(case_id, invitee_id) WHERE status='pending'`; status/role checks |
| `evidence` | evidence items | unique `evidence_number`, `storage_path`; `sha256 ~ '^[0-9a-f]{64}$'`; `size_bytes > 0`; **partial unique** `(case_id, sha256) WHERE parent_id IS NULL`; self-parent check; FKs `RESTRICT`; **write-once trigger** |
| `evidence_metadata` | acquisition metadata (+ JSONB `extra`) | unique `evidence_id` |
| `chain_of_custody` | tamper-evident custody ledger | unique `(evidence_id, sequence)`; unique `entry_hash`; action + hash-format checks; **append-only triggers** |
| `evidence_transfers` | custody transfers | **partial unique** `(evidence_id) WHERE status='pending'`; `from_user_id <> to_user_id`; kind/status checks |
| `storage_objects` | vault object tracking (pending/committed/orphaned/deleted) | unique `path`; state check |
| `mfa_credentials` | TOTP secret (Fernet ciphertext + `key_id`), `last_used_counter`, lockout | unique `user_id` |
| `mfa_recovery_codes` | HMAC-hashed single-use codes | unique `(user_id, code_hash)` |
| `user_sessions` | session per login; hash of current refresh `jti`, step-up time, revocation | index `(user_id, revoked_at)` |
| `email_verifications`, `password_resets` | one-time tokens (SHA-256 only) | unique `token_hash` |
| `audit_logs` | global hash chain | unique `entry_hash`; outcome/hash checks; indexes on type, category, actor+time, case; **append-only triggers** |
| `audit_checkpoints` | Ed25519 checkpoints | unique `last_log_id`; **append-only triggers** |

## Hash-chain definitions

* Audit: `entry_hash = SHA256(prev_hash ‖ "|" ‖ canonical_json({event_type, category, outcome, actor_id, ip_address, user_agent, request_id, resource_type, resource_id, case_id, details, created_at}))`; genesis `prev_hash = 64×"0"`.
* Custody: same construction per evidence item over `{evidence_id, case_id, sequence, actor_id, action, previous_state, new_state, hash_info, transfer_id, verification, timestamp}`.
* `canonical_json`: sorted keys, no whitespace, ASCII-escaped, UTF-8; timestamps `YYYY-MM-DDTHH:MM:SS.ffffffZ`.
* Checkpoint message: `tracora-audit-checkpoint-v1|<last_log_id>|<entries_count>|<chain_hash>`, signed with Ed25519.

## Cascade policy

`RESTRICT` for everything that is evidence or history (users, cases→evidence, evidence→custody/transfers/metadata). `CASCADE` only for
data that is meaningless without its owner and holds no evidentiary value: memberships of a case, profile/MFA/session/token rows of a user, role↔permission links.

## Row-Level Security (optional hardening)

`flask db-harden` enables and **forces** RLS on `evidence`, `evidence_metadata`, `chain_of_custody`, `evidence_transfers`. Policies call
`SECURITY DEFINER` helper functions (`tracora_is_case_member`, `tracora_can_read_case`) using transaction-local settings `app.user_id` and `app.global_read`
that the application sets at the start of every transaction (`RLS_ENABLED=true`). Without an identity nothing is visible (deny by default). Superusers always bypass RLS.

## Migrations

```bash
export DATABASE_URL=postgresql://owner:***@host/db
flask --app wsgi db upgrade        # apply (CI/pre-deploy)
flask --app wsgi db downgrade 0001 # remove only the security triggers (rollback of 0002)
flask --app wsgi db migrate -m "…" # autogenerate a new revision, then REVIEW it by hand
```
Migration safety: additive changes first, never edit applied revisions, run `upgrade → downgrade → upgrade` on a scratch DB (automated in `tests/test_database.py`),
and take a backup before destructive revisions. Triggers are in their own revision so they can be reasoned about separately.
