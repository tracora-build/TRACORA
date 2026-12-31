# TRACORA Backend – Test Report

All numbers below come from test runs executed in the build sandbox during this delivery. Nothing is estimated.

## Environment

| Item | Value |
|---|---|
| Python | 3.11.2 |
| PostgreSQL | 15.19 (local server, isolated database `tracora_test`, dropped and recreated per session) |
| Key packages | Flask 3.0.3, SQLAlchemy 2.0.36, Alembic 1.13.3, Werkzeug 3.0.6, pytest 8.3.3 |
| Schema creation in tests | real Alembic migrations (`0001`, `0002`), **not** `create_all()` |
| Safety | `TestingConfig` refuses any database whose name does not end in `_test` |

## Result

```
pytest tests -q --cov=app
179 passed in ~35-42 s          (two consecutive full runs: 179 passed, 179 passed)
TOTAL statement coverage: 93 % (3725 statements, 263 missed)
pytest -m concurrency: 6 passed
```

| Test file | Tests | Focus |
|---|---:|---|
| `test_auth.py` | 20 | registration, email verification, login, enumeration resistance, lockout, refresh rotation + **reuse detection**, logout/sessions, password change/reset, token expiry, step-up, error envelope |
| `test_users.py` | 9 | profile, mass-assignment, admin user management, activation mode, role change rules |
| `test_investigators.py` | 7 | profiles, search/filter, privileged fields, duplicate badge, assignment visibility |
| `test_cases.py` | 15 | CRUD, IDOR (404 not 403), oversight roles, admin has no case access, close/archive, invitations (accept/reject/revoke/expiry), member rules, last-lead, supervisor assignment, activity |
| `test_acquisition.py` | 25 | upload + hashing, validation matrix (ext/MIME/magic/UTF-8), size limits, filename traversal, duplicates, EICAR, ClamAV (fake clamd), storage outage, upload verification, DB failure cleanup, orphan tracking + cleanup, derivatives, SMTP backend (mock) |
| `test_evidence.py` | 15 | retrieval/filter/sort, cross-case IDOR, integrity verify, **tamper + missing object detection**, signed URLs, status machine, archive step-up, DB write-once triggers, check constraints, Supabase REST contract (mocked), memory-storage production ban |
| `test_custody.py` | 8 | sequence + chain verification, state snapshots, no write API, DB append-only, **privileged tampering detected**, deleted entry detected, authorisation |
| `test_transfers.py` | 14 | push/pull flows, reject/cancel/expire, recipient validation, case-closure interplay, **3 concurrency tests** (parallel offers → exactly one; parallel accepts → applied once; accept vs cancel consistent) |
| `test_mfa.py` | 16 | full lifecycle, setup step-up, encryption at rest, **OTP replay**, time window, recovery codes (single use, regeneration), lockout, challenge-token tampering, disable, **key rotation**, **concurrent OTP (6 parallel → exactly 1 success)**, **concurrent recovery code (exactly 1)** |
| `test_audit.py` | 14 | event coverage, access control + denial auditing, chain verification, checkpoints, DB immutability, **tamper / deletion / forged-checkpoint detection**, signed export + offline verifier (forged, truncated, wrong key), partial export anchoring, secret redaction, **12 concurrent writers keep a linear chain** |
| `test_reports.py` | 8 | PDF generation + headers, report data content, integrity failure surfaced, seal verification, authorisation matrix, auditor read-only behaviour, audit of generation, empty case |
| `test_security.py` | 16 | headers/request-id, deny-by-default (fresh app), every route declares a policy and rejects anonymous calls, CORS, size/content-type limits, **rate limiting (429 envelope)**, 500 leakage, SQL-injection payloads, Argon2id, JWT forgery (`alg=none`, wrong key, missing `sid`), production config validation, test-DB guard, log redaction, **RLS policies with a non-owner role**, API-doc coverage guard |
| `test_dashboard.py` | 7 | scoping per role, counters, pending items, security-event isolation |
| `test_database.py` | 5 | **migration upgrade → downgrade → upgrade on a scratch DB**, idempotent seeding, CLI commands, constraints |

## Additional run: application connected as a non-owner role with RLS enforced

An opt-in harness mode (`TRACORA_TEST_RLS=1`) applies `flask db-harden`, connects the app as a least-privilege role and sets `RLS_ENABLED=true`.
Subset executed (cases, acquisition, transfers, reports, dashboard, evidence, custody, auth, users, MFA, investigators): **131 passed, 13 failed**.
All 13 failures are *test-harness* artefacts, not application-flow failures: the tests either read/modify rows directly through SQLAlchemy without a user identity
(RLS correctly returns no rows – deny by default), or need owner privileges (`ALTER TABLE … DISABLE TRIGGER`), or assert the trigger error text where the
least-privilege role is refused earlier by `permission denied`. The end-to-end transfer/concurrency, report and dashboard flows passed under RLS.
This mode is **not** part of the default suite and has not been made fully green.

## What was NOT executed / limitations of this evidence

* **Live Supabase Storage**: not available in the sandbox. The REST contract (URLs, headers, status handling, signed URL assembly, privacy check) is unit-tested with mocked HTTP; the real service may differ in details (e.g. response shapes). Smoke-test against a real project (`flask check-security`, one upload + download URL) before relying on it.
* **Real ClamAV daemon**: only a protocol-level fake `clamd` was used.
* **Real SMTP server**: mocked `smtplib`.
* **Redis-backed rate limiting** and multi-worker deployments: only the in-memory limiter was exercised.
* **Render deployment** (`render.yaml`): written but not executed. **Gunicorn smoke test (executed once, manually)**: `TRACORA_ENV=production` with freshly generated keys, 2 workers, migrated PostgreSQL database – `GET /api/health` → 200 with HSTS/CSP headers and the configured CORS origin, a bad login → generic 401 envelope, anonymous `/users/me` → 401. Starting the production profile without `SECRET_KEY`/`JWT_SECRET_KEY`/key material/Supabase/SMTP settings aborts with a `ConfigError` listing every problem.
* **Load/performance, fuzzing and third-party penetration testing**: not performed. Large uploads (> 50 MB) are not supported by design.
* **Browser/React integration** was not tested; CORS behaviour is tested at the HTTP level only.
* Coverage gaps (7 %): mostly defensive error branches (SMTP/ClamAV error paths partly covered), CLI interactive prompts, and a few validation helpers.
* Tests that simulate a malicious DBA do so by disabling triggers inside the test transaction and then rolling back; they demonstrate *detection*, not prevention.

## Reproduce

```bash
cd backend && pip install -r requirements-dev.txt
export TEST_DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:5432/tracora_test
pytest -q --cov=app
```
