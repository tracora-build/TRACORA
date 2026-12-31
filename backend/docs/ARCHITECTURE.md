# TRACORA Architecture

## Overview

```mermaid
flowchart LR
    React[React SPA] -- HTTPS JSON / multipart --> API
    subgraph Backend [Flask application factory]
        API[Blueprints /api/v1] --> MW[Middleware: request-id, headers, deny-by-default]
        MW --> AUTH[utils.auth: JWT + session + RBAC + step-up]
        AUTH --> SVC[Services: transactions + business rules]
        SVC --> ORM[(SQLAlchemy models)]
        SVC --> SIGN[Ed25519 key ring]
        SVC --> ENC[Fernet key ring]
        SVC --> STORE[Storage service]
        SVC --> SCAN[Malware scan service]
        SVC --> MAIL[Email service]
    end
    ORM --> PG[(PostgreSQL<br/>triggers + optional RLS)]
    STORE -- service-role key, server side only --> SB[(Supabase Storage<br/>private bucket evidence-vault)]
    SCAN --> CLAM[ClamAV clamd]
    React -. signed URL, 120 s .-> SB
```

## Layering rules

| Layer | Responsibility | Must not |
|---|---|---|
| `routes/` | HTTP: parse + validate (`utils.validation`), call one service, shape the envelope | contain business logic or commit |
| `services/` | Authorisation (`case_service.authorize_case`), business rules, **transaction boundaries** (one commit per operation) | import from `routes` |
| `models/` | Schema, constraints, serialisation (`to_dict`) | query other tables or call services |
| `utils/` | Pure helpers (hashing, signing, validation, responses, auth decorators) | hold state |
| `middleware/` | Cross-cutting request hooks | know about domain objects |

Circular imports are avoided by one-directional dependencies (`routes → services → models/utils`) and two deliberate
function-level imports (`auth_required → audit_service`, `evidence_service → transfer_service`).

## Request lifecycle

```mermaid
sequenceDiagram
    participant C as Client
    participant M as Middleware
    participant A as auth_required
    participant S as Service
    participant D as PostgreSQL
    C->>M: HTTP request
    M->>M: request id, size limit, deny-by-default policy check
    M->>A: route handler
    A->>D: validate JWT, load user + session (revocation check)
    A->>A: global permission / step-up check
    A->>S: current_user + validated payload
    S->>D: authorize_case (membership), row locks
    S->>D: business change + custody entry + audit entry
    S->>D: COMMIT (single transaction)
    S-->>C: unified JSON envelope
    Note over M,C: after_request adds security headers; errors → errors.py handlers (rollback)
```

## Transaction and concurrency design

* **Single commit per operation.** Services stage changes (`flush`) and commit once; the error handler rolls back on any exception.
  Failure-path security events (failed login, denied access, MFA failure) are committed explicitly before the error is raised.
* **Row-level locking** (`SELECT … FOR UPDATE`) serialises: evidence custody operations (evidence row), transfers (evidence then transfer), refresh rotation (session row),
  MFA verification (credential row), case lifecycle (case row), login counters (user row). `populate_existing` prevents stale identity-map reads after waiting on a lock.
* **Audit chain**: `pg_advisory_xact_lock` serialises audit writers across transactions; the lock is held until the business transaction commits, so chain order equals commit order.
* **Database backstops**: partial unique indexes (one pending transfer / invitation, unique original SHA-256 per case), check constraints, FKs with `RESTRICT`, immutability triggers.
* Lock order is fixed (evidence → transfer; case → membership) to avoid deadlocks.

## Evidence acquisition flow

```mermaid
flowchart TD
    A[multipart upload] --> B[authorize_case evidence:upload + case writable]
    B --> C[read ≤ MAX bytes]
    C --> D[sanitize name, validate ext / MIME / magic bytes]
    D --> E[SHA-256, duplicate check]
    E --> F{malware scan}
    F -- infected --> X[reject 422 + audit]
    F -- clean --> G[commit storage_objects: pending]
    G --> H[upload to vault]
    H --> I[verify size + re-download hash]
    I -- fail --> Y[delete object, mark deleted/orphaned, 502]
    I -- ok --> J[DB txn: evidence + metadata + custody 'acquired' + audit + storage_object committed]
    J -- error --> Y
    J --> K[201 + evidence]
```

## Key management

| Key | Purpose | Format / location | Rotation |
|---|---|---|---|
| `SECRET_KEY` | MFA challenge tokens (itsdangerous), recovery pepper default | env | restart; invalidates open challenges |
| `JWT_SECRET_KEY` | HS256 JWT signing | env | invalidates all tokens |
| `MFA_ENCRYPTION_KEYS` | Fernet encryption of TOTP secrets | `kid:key,…` first = primary | prepend new, run `flask rotate-mfa-keys`, then drop old |
| `AUDIT_SIGNING_KEYS` | Ed25519: checkpoints, exports, report seals | `kid:base64(raw private),…` first signs | prepend new; keep old ones to verify history |
| `SUPABASE_SERVICE_ROLE_KEY` | vault access | env, backend only | rotate in Supabase |

## Operations

* CLI: `flask --app wsgi {seed-rbac, create-admin, audit-checkpoint, audit-verify, cleanup-orphans, rotate-mfa-keys, purge-expired, db-harden, check-security}`.
* Health: `GET /api/health` (database round trip). Deployment: gunicorn (`gunicorn.conf.py`), Render blueprint (`render.yaml`) with pre-deploy migrations and cron jobs.
