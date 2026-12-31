# TRACORA Security

This document lists the controls that are **implemented and tested**, the controls that are **only partly
implemented or need deployment-time work**, and the **residual risks**. No system is perfectly secure; nothing here
should be read as an absolute guarantee. Test evidence is in `TEST_REPORT.md`.

## 1. Threat model (summary)

| Threat | Primary controls |
|---|---|
| Credential stuffing / brute force | Argon2id, per-account lockout, per-IP rate limits, generic errors, timing equalisation |
| Token theft | 15-min access tokens, rotating refresh tokens + reuse detection, server-side session revocation |
| Account takeover | TOTP MFA with replay prevention + lockout, step-up for sensitive actions, notification mails |
| IDOR / privilege escalation | Deny-by-default routing, case-membership checks in the service layer, 404-for-unrelated, allow-listed payloads |
| Evidence tampering | SHA-256 at acquisition, write-once DB columns, private vault, integrity verification, hash-chained custody |
| Log / history rewriting | Append-only triggers, hash chain, Ed25519 checkpoints, signed exports, offline verifier |
| Malicious uploads | Extension allow-list, MIME + magic-number checks, size limit, optional ClamAV, forced download via signed URL |
| Injection | SQLAlchemy parameterised queries only, strict validation, LIKE-escaping |
| Secrets exposure | Env-only secrets, production config validation, log redaction, vault key never leaves backend |

## 2. Implemented controls

### Identity
* **Passwords**: Argon2id (m=64 MiB, t=3, p=4 default; production refuses weaker than OWASP minimum), transparent rehash,
  12-char policy, never logged or returned.
* **JWT**: HS256 pinned (`alg=none`/foreign keys rejected – tested), `sub` + `sid` claims, access/refresh type separation,
  every token validated against its server-side `user_sessions` row (revocation is immediate; a deactivated user is locked out at once).
* **Refresh rotation**: only the SHA-256 of the current refresh `jti` is stored. Presenting a superseded token revokes *all*
  sessions of the user and writes a `security` audit event. Rotation is serialised with `SELECT … FOR UPDATE`, so a concurrent
  double-refresh is treated as reuse (clients must not refresh in parallel).
* **Brute-force**: 5 failures → 15-min lock (counted per account), plus Flask-Limiter per route/IP. Locked, unknown and wrong-password
  responses are indistinguishable (`invalid_credentials`).
* **Registration / reset**: duplicate registration and unknown-email reset return the same generic `202`. Verification/reset tokens are 256-bit,
  stored hashed, single-use, expiring; password reset revokes all sessions.
* **Admin activation**: `REQUIRE_ADMIN_ACTIVATION=true` (default) keeps self-registered accounts inactive until an administrator approves them.

### MFA
* TOTP (RFC 6238, SHA-1/6 digits/30 s – the interoperable authenticator profile), ±1 step tolerance.
* Secret generated with `pyotp.random_base32()` (160 bit), stored **Fernet-encrypted** with a key id (`MFA_ENCRYPTION_KEYS`, first key encrypts). `flask rotate-mfa-keys` re-encrypts under the primary key.
* **Replay prevention**: the highest accepted counter is persisted; counters ≤ that value are refused. The credential row is locked (`FOR UPDATE`) for the whole verify-and-issue-session transaction, so concurrent identical codes yield exactly one success (tested with 6 parallel requests).
* 10 recovery codes (80-bit), stored as HMAC-SHA-256 with a server pepper, consumed with an atomic `UPDATE … WHERE used_at IS NULL` (parallel use → one winner, tested). Regeneration invalidates old codes.
* 5 failed attempts (OTP or recovery) → 15-min lockout shared across factors. Enrolment, disabling and regeneration require step-up.
* **Step-up**: `POST /auth/step-up` = password (+ current factor when MFA is on); valid for 5 min per session.

### Authorisation
* Global RBAC (`admin`, `supervisor`, `investigator`, `auditor`) × resource-level **case membership** (`lead`, `investigator`, `reviewer`, `observer`).
* `admin` deliberately has **no** access to case evidence (least privilege / separation of duties); `auditor` and `supervisor` have read-only oversight.
* `middleware/access_control.py` refuses any `/api` route lacking an explicit `@public` / `@auth_required` declaration; a test asserts that
  every registered route declares a policy and that every authenticated route rejects anonymous requests.
* Privileged self-modification is blocked (no self-deactivation, no self-role-change); role changes and deactivation revoke sessions.
* Mass assignment is prevented by strict allow-list schemas: unknown fields are rejected with 422.

### Evidence and storage
* Pipeline: validate → SHA-256 → malware scan → upload → **read-back verification (size + hash)** → single DB transaction (evidence, metadata, custody, audit, storage-object link).
* A `storage_objects` row is committed *before* bytes are uploaded; failures delete the object, otherwise it is flagged `orphaned` and `flask cleanup-orphans` removes it.
* Original evidence is immutable: DB trigger blocks changes to `sha256, size_bytes, storage_path, original_filename, case_id, parent_id, …` and deletion. Derivatives are separate rows.
* Duplicate originals (same SHA-256) in a case are rejected.
* Vault: private bucket, backend-only service-role key, signed URLs of ≤ 300 s issued only after authorisation, every issuance logged to custody + audit. `flask check-security` asserts the bucket is private.
* Filenames are reduced to `[A-Za-z0-9._-]`; storage paths are server-generated (`cases/<case>/<evidence>/<name>`); the client MIME type is never trusted.

### Chain of custody and audit
* `chain_of_custody`: per-evidence hash chain (`entry_hash = SHA256(prev_hash | canonical JSON)`), unique `(evidence_id, sequence)`, evidence row locked while appending. No write API exists.
* `audit_logs`: global hash chain, writers serialised by a PostgreSQL advisory lock, entry committed atomically with the business change. Secrets are scrubbed from details.
* `audit_checkpoints`: Ed25519 signature over `(last id, count, head hash)`; verification detects altered, removed or truncated history that is covered by a checkpoint.
* Exports are Ed25519-signed; `scripts/verify_audit_export.py` verifies them offline using only the `cryptography` package and an out-of-band public key.
* Triggers block `UPDATE/DELETE/TRUNCATE` on all three tables (tested, including simulated privileged tampering that is then *detected*).

### Platform
* Security headers (CSP `default-src 'none'`, nosniff, DENY framing, no-store, HSTS in production), request IDs, JSON body cap (256 KiB), upload cap, CORS allow-list without credentials.
* Structured JSON logs with redaction of tokens/passwords/Authorization headers; unhandled errors return a generic 500 with a request ID only.
* Production config validation (`ProductionConfig.validate`) refuses weak/missing secrets, wildcard CORS, in-memory storage, mail `memory` backend, weak Argon2.
* Pinned dependencies; the test database name must end with `_test` (enforced in code).
* Optional PostgreSQL **Row-Level Security** (`flask db-harden`): policies on `evidence`, `evidence_metadata`, `chain_of_custody`, `evidence_transfers` driven by per-transaction `app.user_id` / `app.global_read`; verified with a non-owner role in `test_row_level_security_policies`.

## 3. Database-owner and administrator limitations (read this)

* A PostgreSQL **superuser or the table owner can disable triggers, bypass RLS and rewrite any row**. The triggers protect against
  application bugs and ordinary application credentials, not against a malicious DBA.
* For that threat TRACORA provides **tamper evidence, not tamper prevention**: hash chains and Ed25519 checkpoints make modification
  detectable *if* (a) checkpoints are created regularly (`flask audit-checkpoint`, cron provided), (b) the signing private key is not accessible to the
  DBA, and (c) exports/public keys are held by an independent party. An attacker holding **both** database ownership and the signing key
  can forge a consistent history.
* Run the web application with a **non-owner, least-privilege role** (`flask db-harden --app-role <role>`): it receives DML only, with
  `UPDATE/DELETE/TRUNCATE` revoked on the append-only tables, and migrations run with the owner role in the deploy step.
* The platform administrator role cannot read case evidence through the API, but anyone with database or Supabase dashboard access can.
* Evidence bytes are protected by Supabase's at-rest encryption and private bucket policy; TRACORA does not add application-layer encryption of the files (see residual risks).

## 4. Backup and recovery

1. **Database**: daily `pg_dump -Fc` plus WAL archiving / managed PITR; test restores quarterly. Restore into a scratch database, then run
   `flask audit-verify` and the per-evidence custody verification before promoting.
2. **Vault**: enable Supabase bucket versioning/backups or replicate with `rclone`. After restoring both, run integrity verification for all evidence (`POST /evidence/{id}/verify`).
3. **Keys**: back up `MFA_ENCRYPTION_KEYS`, `AUDIT_SIGNING_KEYS`, `SECRET_KEY`/`JWT_SECRET_KEY` in a secret manager with split custody. Losing the MFA keys locks MFA users out
   (recovery: admin re-enrolment); losing audit keys makes old checkpoints unverifiable.
4. **Rotation**: prepend a new `kid:key`; keep old audit keys forever (verification) and old MFA keys until `flask rotate-mfa-keys` completes. Rotating `JWT_SECRET_KEY` signs everybody out.
5. Store off-site copies of signed audit exports (e.g. weekly) with the verification public key.

## 5. Incident response runbook

| Signal | First actions |
|---|---|
| `auth.refresh_reuse_detected` | The user's sessions were already revoked. Contact the user, force password reset, review `auth.*` events for the IP/user agent. |
| `evidence.integrity_failed` | Quarantine the evidence, freeze transfers, run verification on sibling items, compare with the Supabase object version history/backups, preserve logs, notify the case lead. |
| `GET /audit/verify` invalid / `flask audit-verify` exit 1 | Treat as a potential insider/DB compromise: snapshot the database, export the last good signed bundle, identify the first broken entry id, rotate DB credentials and signing keys. |
| Spike in `authz.case_access_denied` | Possible IDOR probing: review actor/IP, deactivate the account if malicious, add IP blocks upstream. |
| Suspected key leak | Rotate the key as above, revoke all sessions (`JWT_SECRET_KEY`), re-issue Supabase service key, review `audit.exported` events. |
| `malware_detected` | Preserve the audit entry, notify the lead; the file was **not** stored. |

Security monitoring: ship JSON logs (request id, user id, status) to your SIEM; alert on 5xx rate, 401/403/429 spikes, `category=security` audit events, and failed `audit-verify` cron runs.

## 6. Residual risks and known limitations

* **Rate limiting** uses in-memory counters by default; behind several workers/instances configure `RATELIMIT_STORAGE_URI` (Redis). Per-account lockout (database) is not affected.
* **Account lockout can be abused for denial of service** against a known email (mitigated by a short 15-minute window and per-IP limits).
* **JWT HS256 with a shared secret**: any component holding `JWT_SECRET_KEY` can mint tokens (but not valid sessions: a matching `user_sessions` row is required).
* **Uploads are buffered in memory** (default cap 50 MB). Very large disk images need a direct-to-storage resumable upload design (not implemented).
* **Malware scanning** requires a reachable ClamAV daemon (`MALWARE_SCAN_MODE=clamav`). The `builtin` mode only detects the EICAR test string. With `none`, files are marked `not_scanned`.
* **Supabase integration** is implemented against the documented Storage REST API and unit-tested with mocked HTTP; it was **not exercised against a live Supabase project** in this delivery.
* **Email delivery** (SMTP) is tested with mocks only. Email addresses are not re-verified when changed (changing email is not offered by the API).
* TOTP shared secrets are inherently phishable; WebAuthn is not implemented.
* Application-level encryption of evidence payloads (per-object keys) and WORM/object-lock retention are not implemented.
* RLS is opt-in, and is bypassed by superusers by definition.
* No CAPTCHA / anomaly detection; no IP allow-listing.
* The signed report seal covers the report *data* (canonical JSON), not the PDF byte stream.
