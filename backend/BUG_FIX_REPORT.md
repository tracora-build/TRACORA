# TRACORA Backend – Bug Fix Report

Defects found while building and testing this delivery (a fresh code base: there is no prior release, so these are
development-time findings). Only issues that actually occurred or were identified in review are listed.

## Application defects

| # | Found by | Symptom | Root cause | Fix | Regression test |
|---|---|---|---|---|---|
| 1 | `test_cases.py` (4 failures, HTTP 500) | Accepting an invitation, changing roles, leaving a case and supervisor assignment failed with `FOR UPDATE cannot be applied to the nullable side of an outer join` | `CaseMembership.user` is eager-loaded (`lazy="joined"`), so `SELECT … FOR UPDATE` locked an outer-joined table | `with_for_update(of=CaseMembership)` in `case_service._add_membership`; all other lock sites were audited and already use `of=` or select entities without joined loads | `test_invitation_flow`, `test_member_management_and_last_lead`, `test_member_cannot_remove_others_without_capability`, `test_supervisor_direct_assignment` |
| 2 | Review of generated Alembic `env.py` | `fileConfig()` with the default `disable_existing_loggers=True` would silence the application's structured loggers (audit/security logs) after any migration run inside the process | Alembic template default | `disable_existing_loggers=False` in `migrations/env.py` | exercised by every test session (migrations run in-process) |
| 3 | Review while writing the upload tests | `original_filename` was persisted exactly as sent by the client (could contain path segments or control characters) and later echoed in API responses | Only the storage name was sanitised | Stored/returned `original_filename` is now reduced to its base name with non-printable characters removed (storage name remains fully sanitised) | `test_filename_sanitisation_blocks_traversal` |
| 4 | Design review of concurrency paths | Rows re-read after waiting on a `FOR UPDATE` lock could be served from the SQLAlchemy identity map with stale values (would have broken refresh-reuse detection and OTP replay protection under concurrency) | ORM identity-map caching | `populate_existing` on every locked re-read (session, MFA credential, user, transfer) | `test_concurrent_otp_verification_accepts_exactly_one`, `test_refresh_rotation_and_reuse_detection`, `test_concurrent_accept_applies_once` |

Items 2–4 were identified before they produced a failing test; they are included for transparency, and each now has test coverage.

## Test-suite defects (not application bugs)

| Test | Problem | Correction |
|---|---|---|
| `test_get_list_filter_sort` | Helper sent `application/pdf` for a `.log` file (the validator correctly returned `mime_mismatch`) | helper now takes a `mime` argument |
| `test_status_transitions` | Expected `under_analysis → under_analysis` to succeed after verification | Expectation corrected (verification never silently changes an analysis status; transition chain extended) |
| `test_report_authorisation` | Expected 404 for the admin; the correct response is 403 (admin lacks `reports:generate`) | Expectation corrected |
| `test_security_headers_and_request_id` | Werkzeug's test client refuses header values with newlines | Used a hostile-but-sendable request id |
| `test_rate_limiting_returns_429_envelope` | Flask-Limiter has no storage when `RATELIMIT_ENABLED=false` | Added `TEST_RATELIMIT_ENABLED`; the test builds a dedicated app with the limiter on and restores the global state afterwards |
| several | Leftover no-op lines in draft tests | Removed |

## Known open issues / limitations (not fixed)

* Concurrent refresh requests with the **same** refresh token are indistinguishable from token theft and revoke all sessions (documented; clients must serialise refreshes).
* The RLS-enforced harness mode is not fully green because ~13 tests access the database directly without a user identity (see `TEST_REPORT.md`).
* Supabase Storage, ClamAV, SMTP and Redis were verified only against mocks/fakes in this environment.
* See `docs/SECURITY.md` §6 for residual security risks.
