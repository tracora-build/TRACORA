# TRACORA API Documentation

Base URL: `https://<host>/api/v1` (health check: `GET /api/health`). All bodies are JSON unless stated
otherwise (`multipart/form-data` for evidence uploads, `application/pdf` for reports).

## Conventions

**Success** (`200/201/202`)

```json
{ "status": "success", "message": "Operation completed successfully.", "data": {} }
```

**Error** (`4xx/5xx`)

```json
{ "status": "error", "code": "validation_error", "message": "Invalid request.",
  "details": { "email": "Must be a valid email address." }, "request_id": "9f1c…" }
```

**Pagination** – list endpoints return `data = { "items": [...], "pagination": { "page", "per_page", "total", "pages" } }`.
Query: `?page=1&per_page=20` (max 100). **Sorting**: `?sort=-created_at,title` (allow-listed fields; unknown fields → 422).
**Filtering**: documented per endpoint; unknown filter values → 422.

**Authentication**: `Authorization: Bearer <access_token>`. Access tokens live 15 min, refresh tokens 7 days and are
rotated on every use (`POST /auth/refresh` must be called with the *refresh* token). Re-using an already rotated refresh
token revokes **all** sessions of the user (`code: refresh_token_reuse`).

**Step-up**: endpoints marked 🔐 require a recent `POST /auth/step-up` (default window 5 min) else `403 step_up_required`.

**Resource authorisation**: case-scoped resources return `404` to non-members (never `403`) so identifiers cannot be
enumerated. Members lacking a capability receive `403`. See *Case roles* below.

**Common status codes**: 400/422 validation, 401 authentication, 403 forbidden / step-up, 404 not found or not visible,
409 state conflict, 413 payload too large, 415 unsupported media type, 429 rate limited (`Retry-After`), 502/503 dependency failure.

**Common error codes**: `validation_error`, `invalid_credentials`, `token_expired`, `token_revoked`, `invalid_token`,
`refresh_token_reuse`, `step_up_required`, `forbidden`, `not_found`, `conflict`, `rate_limited`, `mfa_locked`,
`invalid_mfa_code`, `case_not_writable`, `duplicate_evidence`, `malware_detected`, `unsupported_file_type`,
`mime_mismatch`, `content_mismatch`, `payload_too_large`, `evidence_restricted`, `transfer_pending`, `storage_error`.

## Case roles

| Capability | lead | investigator | reviewer | observer | `cases:read_all` (auditor/supervisor, non-member) |
|---|:--:|:--:|:--:|:--:|:--:|
| read case / evidence metadata / custody | ✔ | ✔ | ✔ | ✔ | ✔ |
| upload evidence, derivatives | ✔ | ✔ | | | |
| download URL, verify integrity | ✔ | ✔ | ✔ | | |
| update evidence title/description, transfer custody | ✔ | ✔ | | | |
| quarantine / archive / release evidence | ✔ | | | | |
| generate report | ✔ | ✔ | ✔ | | ✔ (no live verification) |
| update/close/archive case, invite, manage members | ✔ | | | | |

## Authentication – `/auth`

| Endpoint | Auth | Description |
|---|---|---|
| `POST /auth/register` | public, 10/h | Body `email, password, full_name`. Always `202` with a generic message (no account enumeration). Role is fixed to `investigator`. |
| `POST /auth/verify-email` | public | Body `token`. Activates the account unless `REQUIRE_ADMIN_ACTIVATION=true`. |
| `POST /auth/resend-verification` | public, 5/h | Body `email`. Generic `202`. |
| `POST /auth/login` | public, 10/min | Body `email, password`. Returns tokens, or `{mfa_required: true, mfa_token}` when MFA is on. |
| `POST /auth/login/mfa` | public, 10/min | Body `mfa_token` + exactly one of `code` (6-digit TOTP) / `recovery_code`. |
| `POST /auth/refresh` | refresh token | Rotates the refresh token; returns a new token pair. |
| `POST /auth/logout` | bearer | Revokes the current session. |
| `POST /auth/logout-all` | bearer | Revokes every session. |
| `GET /auth/sessions` | bearer | Lists active sessions (`current: true` marks this one). |
| `DELETE /auth/sessions/{session_id}` | bearer | Revokes one of *your* sessions. |
| `POST /auth/password/change` | bearer | Body `current_password, new_password`. Revokes other sessions. |
| `POST /auth/password/forgot` | public, 5/h | Body `email`. Generic `202`. |
| `POST /auth/password/reset` | public | Body `token, new_password`. Revokes all sessions. |
| `POST /auth/step-up` | bearer | Body `password` (+ `code` or `recovery_code` if MFA enabled). Opens the step-up window. |

Password policy: 12–128 chars with lower, upper, digit and symbol.

## MFA – `/mfa`

| Endpoint | Auth | Description |
|---|---|---|
| `GET /mfa/status` | bearer | `enabled, setup_pending, recovery_codes_remaining, locked`. |
| `POST /mfa/setup` | bearer 🔐 | Returns `secret` and `provisioning_uri` **once**. The secret is stored Fernet-encrypted. |
| `POST /mfa/confirm` | bearer | Body `code`. Enables MFA, returns 10 single-use `recovery_codes` **once**. |
| `POST /mfa/disable` | bearer 🔐 | Removes the credential and recovery codes; other sessions are revoked. |
| `POST /mfa/recovery-codes/regenerate` | bearer 🔐 | Replaces all recovery codes. |

OTP rules: ±1 time-step tolerance, a code whose counter is ≤ the last accepted counter is rejected (replay), 5 failures →
15 min lockout (`429 mfa_locked`).

## Users, roles – `/users`, `/roles`, `/permissions`

| Endpoint | Permission | Description |
|---|---|---|
| `GET /users/me` | bearer | Own account incl. permissions. |
| `PATCH /users/me` | bearer | Body `full_name` only (mass-assignment protected). |
| `GET /users` | `users:read` | Filters `role, is_active, q`; sort `created_at, email, full_name, last_login_at`. |
| `GET /users/{user_id}` | `users:read` | |
| `PATCH /users/{user_id}/status` | `users:manage` | Body `is_active, reason?`. Deactivation revokes sessions; cannot target yourself. |
| `PATCH /users/{user_id}/role` | `users:manage` 🔐 | Body `role` (`admin, supervisor, investigator, auditor`). Cannot target yourself. |
| `GET /roles` | `users:read` | Roles with their permissions. |
| `GET /permissions` | `users:read` | Permission catalogue. |

## Investigators – `/investigators`

| Endpoint | Permission | Description |
|---|---|---|
| `GET /investigators` | `investigators:read` | Search active investigators: `q, department, specialization, available`. |
| `GET /investigators/me` | bearer | Own profile (404 if none yet). |
| `PUT /investigators/me` | `investigators:read` | Upsert `department, specialization, phone, bio, is_available`. |
| `GET /investigators/{user_id}` | `investigators:read` | |
| `PATCH /investigators/{user_id}` | `investigators:manage` | `badge_number, clearance_level` (`standard, elevated, restricted, top_secret`). |
| `GET /investigators/{user_id}/assignments` | `investigators:read` | Own assignments, or any with `cases:read_all`. |

## Cases – `/cases`, `/invitations`

| Endpoint | Capability | Description |
|---|---|---|
| `POST /cases` | `cases:create` | Body `title, description?, priority?`. Creator becomes `lead`. |
| `GET /cases` | bearer | `scope=mine` (default) or `all` (needs `cases:read_all`); filters `status, priority, q`. |
| `GET /cases/{case_id}` | `case:read` | Includes `my_role`, `my_capabilities`. |
| `PATCH /cases/{case_id}` | `case:update` | `title, description, priority, status` (`open`/`under_review`). |
| `POST /cases/{case_id}/close` | `case:close` | Body `reason`. Refused while transfers are pending. Revokes pending invitations. |
| `POST /cases/{case_id}/archive` | `case:archive` 🔐 | Case must be closed. |
| `GET /cases/{case_id}/activity` | `case:read` | Non-security audit history of the case. |
| `GET /cases/{case_id}/members` | `case:read` | |
| `PATCH /cases/{case_id}/members/{user_id}` | `case:members` | Body `role`. A case always keeps ≥ 1 lead. |
| `DELETE /cases/{case_id}/members/{user_id}` | `case:members` or self | Refused while the member holds custody of evidence. |
| `POST /cases/{case_id}/assignments` | `cases:assign` (global) | Supervisor direct assignment: `user_id, role?`. |
| `POST /cases/{case_id}/invitations` | `case:invite` | Body `user_id, role?, message?`. |
| `GET /cases/{case_id}/invitations` | `case:invite` | Filter `status`. |
| `DELETE /cases/{case_id}/invitations/{invitation_id}` | `case:invite` | Revokes a pending invitation. |
| `GET /invitations` | bearer | Your invitations (default `status=pending`). |
| `POST /invitations/{invitation_id}/accept` | invitee | |
| `POST /invitations/{invitation_id}/reject` | invitee | |

## Evidence acquisition and retrieval

| Endpoint | Capability | Description |
|---|---|---|
| `POST /cases/{case_id}/acquisitions` | `evidence:upload` | `multipart/form-data`: part `file` + optional `title, description, source_device, acquisition_method, acquisition_tool, tool_version, collection_location, collected_at (ISO-8601), notes`. Unknown fields → 422. 60/h. Returns `201` with SHA-256, size, status. |
| `POST /evidence/{evidence_id}/derivatives` | `evidence:upload` | Same form plus required `derivation_note`. Creates a *separate* evidence item linked via `parent_id`; the original is never modified. |
| `GET /cases/{case_id}/evidence` | `evidence:read` | Filters `status, q (title/filename/number/exact sha256), is_derivative, custodian_id`; sort `acquired_at, title, size_bytes, status, evidence_number`. |
| `GET /evidence/{evidence_id}` | `evidence:read` | |
| `PATCH /evidence/{evidence_id}` | `evidence:update` | `title, description` only. Recorded in the custody chain. |
| `PATCH /evidence/{evidence_id}/status` | `evidence:update` / `evidence:status` / `evidence:archive` | Body `status, reason`. Manual targets: `acquired, under_analysis, quarantined, archived, released`. `archived`/`released` need step-up. `verified`/`integrity_failed` are set only by integrity verification. |
| `POST /evidence/{evidence_id}/verify` | `evidence:verify` | Re-hashes the stored object. Returns `{ok, expected_sha256, actual_sha256, …}`; a mismatch sets `integrity_failed`. |
| `GET /evidence/{evidence_id}/download-url` | `evidence:download` | Short-lived (≤ 300 s, default 120 s) signed URL; issuance is written to custody + audit. Quarantined / integrity-failed evidence: lead only. |
| `GET /evidence/{evidence_id}/derivatives` | `evidence:read` | |

Accepted types: pdf, png, jpg/jpeg, gif, bmp, tif/tiff, zip, docx, xlsx, 7z, gz, sqlite/db, pcap/pcapng, e01, wav, mp3, mp4,
mov, txt, log, csv, json, xml, eml and raw artefacts (dd, img, raw, bin, mem, dmp, vmdk, vhd). Executables and scripts are
rejected – submit malware samples inside an archive.

## Chain of custody (read-only API) and transfers

| Endpoint | Capability | Description |
|---|---|---|
| `GET /evidence/{evidence_id}/custody` | `custody:read` | Ordered, hash-chained entries (`sequence, actor, action, previous_state, new_state, hash_info, verification, entry_hash`). |
| `GET /evidence/{evidence_id}/custody/verify` | `custody:read` | Recomputes the chain: `{valid, entries_checked, errors}`. |
| `GET /cases/{case_id}/custody` | `custody:read` | Case-wide custody log. |
| `POST /evidence/{evidence_id}/transfers` | `evidence:transfer` (+ custodian) | Body `to_user_id, reason`. Offer; the recipient must accept. |
| `POST /evidence/{evidence_id}/transfer-requests` | `evidence:transfer` | Body `reason`. Ask the current custodian for custody. |
| `GET /evidence/{evidence_id}/transfers` | `custody:read` | Transfer history. |
| `GET /transfers` | bearer | Filters `direction=incoming|outgoing|all`, `status`. |
| `POST /transfers/{transfer_id}/accept` | responder | Optional `note`. Atomically moves custody. |
| `POST /transfers/{transfer_id}/reject` | responder | Optional `note`. |
| `POST /transfers/{transfer_id}/cancel` | initiator | |

Only one `pending` transfer per evidence item can exist; concurrent attempts yield `409 transfer_pending`.

## Audit – `/audit`

| Endpoint | Permission | Description |
|---|---|---|
| `GET /audit/logs` | `audit:read` | Filters `actor_id, category, event_type, outcome, case_id, since, until`. |
| `GET /audit/verify` | `audit:verify` | Verifies every hash link and checkpoint signature. |
| `POST /audit/checkpoints` | `audit:checkpoint` | Signs the chain head (Ed25519). |
| `GET /audit/checkpoints` | `audit:read` | |
| `GET /audit/export` | `audit:export` 🔐 | `?from_id=1&limit=1000` (max 10 000). Signed bundle; verify offline with `scripts/verify_audit_export.py`. |

## Reports and dashboard

| Endpoint | Permission | Description |
|---|---|---|
| `GET /cases/{case_id}/report.pdf` | `reports:generate` + `report:generate` | `?verify=true|false`. Returns the PDF; seal in headers `X-Report-Id, X-Report-Content-SHA256, X-Report-Signature, X-Report-Signature-Key-Id`. |
| `POST /reports/verify` | `reports:generate` | Body `content_sha256, key_id, signature` → `{valid}`. |
| `GET /dashboard` | bearer | Permission-scoped statistics (`cases, evidence, investigator_activity, recent_activities, investigation_summaries, security_events, pending`). |
| `GET /health` | public | `{database: "ok"}` or `503`; available at `/api/health` and `/api/v1/health`. |
| `GET /api/health` | public | Alias for the public health check; `{database: "ok"}` or `503`. |

## React integration notes

* Keep the access token in memory; keep the refresh token in an `HttpOnly` cookie issued by your BFF or in secure storage.
* Retry a request once after `401 token_expired` by calling `/auth/refresh`; never retry `refresh_token_reuse`.
* CORS allows only the origins in `CORS_ORIGINS`; credentials/cookies are not used by the API.
* Download evidence by redirecting the browser to the signed `url` – the vault credentials never reach React.
