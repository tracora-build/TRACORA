# TRACORA Backend

Digital forensic investigation and evidence-management API: Flask (application factory) · SQLAlchemy · PostgreSQL ·
Flask-JWT-Extended · Argon2id · PyOTP/Fernet · Ed25519 · Supabase Storage · ReportLab.

Principles: **evidence integrity, security, accountability, traceability, reliability.**

| Document | Content |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | layers, flows, concurrency, key management |
| [docs/DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md) | ERD, constraints, hash chains, RLS, migrations |
| [docs/API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md) | every endpoint (kept honest by a test) |
| [docs/SECURITY.md](docs/SECURITY.md) | controls, DBA limitations, runbooks, residual risks |
| [TEST_REPORT.md](TEST_REPORT.md) | what was actually executed and what was not |
| [BUG_FIX_REPORT.md](BUG_FIX_REPORT.md) | defects found while building |

## Quick start

```bash
cd backend
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env                       # then edit; generate secrets with:
python scripts/generate_keys.py
createdb tracora_dev
export FLASK_APP=wsgi.py
flask db upgrade                           # Alembic migrations (not create_all)
flask seed-rbac
flask create-admin --email admin@example.org --name "Platform Admin"   # prompts for password
python run.py                              # http://127.0.0.1:5000/api/health
```
Without Supabase credentials the **development** profile falls back to an in-memory vault (data lost on restart; refused in production).

## Production

```bash
TRACORA_ENV=production gunicorn -c gunicorn.conf.py wsgi:app
```
The app refuses to start with weak/missing secrets (see `ProductionConfig.validate`). Deploy with `render.yaml`
(pre-deploy migrations, health check, hourly audit checkpoints, daily housekeeping). Checklist:

1. Create a **private** Supabase bucket `evidence-vault`; keep the service-role key only in backend env.
2. Run `python scripts/generate_keys.py`, store results in a secret manager.
3. Run migrations as the DB owner; run the app as a non-owner role: `flask db-harden --app-role tracora_app`, then `RLS_ENABLED=true`.
4. Set `CORS_ORIGINS`, `FRONTEND_URL`, SMTP, `RATELIMIT_STORAGE_URI` (Redis), `MALWARE_SCAN_MODE=clamav` (needs clamd).
5. Verify: `flask check-security`, `curl /api/health`, `flask audit-verify`.

## Testing

```bash
# needs a PostgreSQL server; the database name MUST end with _test (it is dropped & recreated)
export TEST_DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:5432/tracora_test
pytest -q                    # ≈ 180 tests, ~40 s
pytest -q -m concurrency     # concurrent MFA / transfer / audit tests only
pytest --cov=app             # coverage
```
The suite builds the schema with the real Alembic migrations in an isolated database and refuses to run against any other database name.

## Operations CLI

`flask seed-rbac | create-admin | audit-checkpoint | audit-verify | cleanup-orphans | rotate-mfa-keys | purge-expired | db-harden | check-security`

Offline audit verification: `python scripts/verify_audit_export.py export.json --public-key audit-key:BASE64`.

## Project layout

```
app/            factory, config, extensions, errors, logging, db_security, cli
  models/       19 SQLAlchemy models → 20 tables (incl. the role↔permission link)
  routes/       13 blueprints under /api/v1
  services/     business logic and transactions
  utils/        auth, security, validation, responses, hashing, signing, mfa_encryption
  middleware/   request_security, access_control (deny-by-default)
migrations/     Alembic (0001 schema, 0002 immutability triggers)
tests/          pytest suite     scripts/   key generation, offline export verifier
```
