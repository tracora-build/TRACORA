import json
import logging
import time
import uuid

import jwt as pyjwt
import pytest
from conftest import PASSWORD
from sqlalchemy import text


def test_security_headers_and_request_id(api):
    r = api.client.get("/api/health", headers={"X-Request-ID": "trace-12345678"})
    assert r.status_code == 200 and r.get_json()["data"]["database"] == "ok"
    h = r.headers
    assert h["X-Content-Type-Options"] == "nosniff" and h["X-Frame-Options"] == "DENY"
    assert "default-src 'none'" in h["Content-Security-Policy"] and h["Cache-Control"] == "no-store"
    assert h["Referrer-Policy"] == "no-referrer" and h["X-Request-ID"] == "trace-12345678"
    bad = api.client.get("/api/health", headers={"X-Request-ID": "bad id <script>alert(1)</script>"})
    assert "script" not in bad.headers["X-Request-ID"] and len(bad.headers["X-Request-ID"]) == 32


@pytest.mark.parametrize("path", ["/api/health", "/api/v1/health"])
def test_health_endpoint_reports_database_status(api, path):
    r = api.client.get(path)
    assert r.status_code == 200
    assert r.get_json()["status"] == "success"
    assert r.get_json()["data"] == {
        "service": "tracora-backend",
        "database": "ok",
    }


@pytest.mark.parametrize("path", ["/api/health", "/api/v1/health"])
def test_health_endpoint_reports_database_failure(api, path, monkeypatch):
    from app.extensions import db

    def fail(_statement):
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(db.session, "execute", fail)
    r = api.client.get(path)
    assert r.status_code == 503
    assert r.get_json()["code"] == "service_unavailable"


def test_deny_by_default_for_undeclared_routes(app):
    from app import create_app
    from app.utils.auth import public
    fresh = create_app("testing")

    @fresh.get("/api/v1/_forgotten")
    def forgotten():
        return {"oops": True}

    @fresh.get("/api/v1/_declared")
    @public
    def declared():
        return {"fine": True}

    client = fresh.test_client()
    r = client.get("/api/v1/_forgotten")
    assert r.status_code == 403 and r.get_json()["code"] == "access_policy_missing"
    assert client.get("/api/v1/_declared").status_code == 200


def test_every_registered_api_route_declares_a_policy(app):
    from app.middleware.access_control import ACCESS_POLICY_ATTR, VALID_POLICIES
    missing = [r.rule for r in app.url_map.iter_rules()
               if r.rule.startswith("/api/") and getattr(app.view_functions[r.endpoint], ACCESS_POLICY_ATTR, None) not in VALID_POLICIES]
    assert missing == []


def test_every_non_public_route_rejects_anonymous_requests(app):
    client = app.test_client()
    for rule in app.url_map.iter_rules():
        view = app.view_functions[rule.endpoint]
        if not rule.rule.startswith("/api/") or getattr(view, "_access_policy", None) != "authenticated":
            continue
        url = rule.rule.replace("<uuid:", "<").replace("<case_id>", str(uuid.uuid4()))
        import re
        url = re.sub(r"<[a-z_]+>", str(uuid.uuid4()), url)
        for method in rule.methods - {"HEAD", "OPTIONS"}:
            r = client.open(url, method=method)
            assert r.status_code == 401, (method, rule.rule, r.status_code)


def test_cors_allows_only_configured_origins(api):
    allowed = api.client.options("/api/v1/auth/login", headers={"Origin": "http://localhost:3000",
                                                                  "Access-Control-Request-Method": "POST"})
    assert allowed.headers.get("Access-Control-Allow-Origin") == "http://localhost:3000"
    assert "Access-Control-Allow-Credentials" not in allowed.headers
    evil = api.client.options("/api/v1/auth/login", headers={"Origin": "https://evil.example",
                                                               "Access-Control-Request-Method": "POST"})
    assert "Access-Control-Allow-Origin" not in evil.headers


def test_request_size_and_content_type_limits(api, app):
    big = {"email": "a@example.test", "password": "x" * (app.config["MAX_JSON_BYTES"] + 10)}
    assert api.post("/auth/login", json=big).status_code == 413
    r = api.post("/auth/login", data="email=a", content_type="application/x-www-form-urlencoded")
    assert r.status_code == 415 and r.get_json()["code"] == "unsupported_media_type"


def test_rate_limiting_returns_429_envelope(monkeypatch):
    from app import create_app
    from app.extensions import limiter
    monkeypatch.setenv("TEST_RATELIMIT_ENABLED", "true")
    fresh = create_app("testing")
    client = fresh.test_client()
    try:
        codes, last = [], None
        for _ in range(12):
            last = client.post("/api/v1/auth/login", json={"email": "rate@example.test", "password": "Wrong!Passw0rd#1"})
            codes.append(last.status_code)
        assert codes[0] == 401 and codes.count(429) >= 1
        assert last.get_json()["code"] == "rate_limited" and last.get_json()["status"] == "error"
        assert "Retry-After" in last.headers
    finally:
        limiter.enabled = False
        if getattr(limiter, "_storage", None) is not None:
            limiter.reset()


def test_internal_errors_do_not_leak_details(api, investigator, monkeypatch):
    from app.services import user_service

    def boom(*a, **k):
        raise RuntimeError("secret internal path /srv/app/db.py password=hunter2")
    monkeypatch.setattr(user_service, "update_profile", boom)
    r = api.patch("/users/me", api.token(investigator), {"full_name": "Valid Name"})
    body = r.get_data(as_text=True)
    assert r.status_code == 500 and "hunter2" not in body and "/srv/app" not in body
    assert r.get_json()["code"] == "internal_error" and r.get_json()["request_id"]


def test_sql_injection_payloads_are_inert(api, investigator):
    token = api.token(investigator)
    api.create_case(token, title="Injection target")
    for payload in ("'; DROP TABLE cases; --", "' OR '1'='1", "%' OR 1=1 --", "\\"):
        assert api.get("/cases", token, query_string={"q": payload}).status_code == 200
        assert api.get("/investigators", token, query_string={"q": payload}).status_code == 200
    assert api.post("/auth/login", json={"email": "' OR 1=1 --", "password": "x"}).status_code == 422
    assert api.get("/cases", token).get_json()["data"]["pagination"]["total"] >= 1


def test_passwords_hashed_with_argon2id(app, investigator):
    from app.extensions import db
    from app.models import User
    with app.app_context():
        stored = db.session.get(User, investigator.id).password_hash
    assert stored.startswith("$argon2id$") and PASSWORD not in stored


def test_jwt_forgery_attempts_rejected(api, app, investigator):
    real = api.login(investigator)
    claims = pyjwt.decode(real["access_token"], options={"verify_signature": False})
    forged_none = pyjwt.encode(claims, key=None, algorithm="none")
    forged_key = pyjwt.encode(claims, "not-the-secret-key-at-all-0123456789", algorithm="HS256")
    for token in (forged_none, forged_key):
        assert api.get("/users/me", token).status_code == 401
    claims_admin = dict(claims, sub=str(uuid.uuid4()))
    assert api.get("/users/me", pyjwt.encode(claims_admin, app.config["JWT_SECRET_KEY"], algorithm="HS256")).status_code == 401
    no_sid = {k: v for k, v in claims.items() if k != "sid"}
    assert api.get("/users/me", pyjwt.encode(no_sid, app.config["JWT_SECRET_KEY"], algorithm="HS256")).status_code == 401


def test_production_config_validation(monkeypatch):
    from app.config import ConfigError, get_config
    for name in ("SECRET_KEY", "JWT_SECRET_KEY", "DATABASE_URL", "MFA_ENCRYPTION_KEYS", "AUDIT_SIGNING_KEYS",
                 "SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "CORS_ORIGINS", "FRONTEND_URL", "SMTP_HOST",
                 "EMAIL_BACKEND"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(ConfigError) as exc:
        get_config("production")
    message = str(exc.value)
    for expected in ("SECRET_KEY", "JWT_SECRET_KEY", "MFA_ENCRYPTION_KEYS", "AUDIT_SIGNING_KEYS", "SUPABASE_URL", "DATABASE_URL"):
        assert expected in message
    from cryptography.fernet import Fernet
    from app.utils.signing import generate_private_key_b64
    monkeypatch.setenv("SECRET_KEY", "s" * 48)
    monkeypatch.setenv("JWT_SECRET_KEY", "j" * 48)
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@db.example/app")
    monkeypatch.setenv("MFA_ENCRYPTION_KEYS", "k1:" + Fernet.generate_key().decode())
    monkeypatch.setenv("AUDIT_SIGNING_KEYS", "a1:" + generate_private_key_b64())
    monkeypatch.setenv("SUPABASE_URL", "https://proj.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "service-key")
    monkeypatch.setenv("CORS_ORIGINS", "https://app.example.com")
    monkeypatch.setenv("FRONTEND_URL", "https://app.example.com")
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    cfg = get_config("production")
    assert cfg.ENV_NAME == "production" and cfg.STORAGE_BACKEND == "supabase" and cfg.HSTS_ENABLED
    monkeypatch.setenv("CORS_ORIGINS", "*")
    with pytest.raises(ConfigError, match="CORS"):
        get_config("production")


def test_testing_config_refuses_non_test_database(monkeypatch):
    from app.config import ConfigError, get_config
    monkeypatch.setenv("TEST_DATABASE_URL", "postgresql://postgres:postgres@127.0.0.1:5432/app_db")
    with pytest.raises(ConfigError, match="_test"):
        get_config("testing")


def test_log_redaction_filter():
    from app.logging_config import JsonFormatter, RedactionFilter
    record = logging.LogRecord("t", logging.INFO, __file__, 1, "Authorization: Bearer abc.def.ghi", (), None)
    record.password = "hunter2"
    record.note = "Bearer sometoken"
    assert RedactionFilter().filter(record)
    out = JsonFormatter().format(record)
    assert "abc.def.ghi" not in out and "hunter2" not in out and "sometoken" not in out and "[REDACTED]" in out


def test_row_level_security_policies(api, app, investigator, make_user):
    """RLS is defence in depth: verified with a NOLOGIN non-owner role (superusers bypass RLS)."""
    from app.db_security import apply_hardening
    from app.extensions import db
    mine_t = api.token(investigator)
    mine = api.evidence(mine_t, api.create_case(mine_t)["id"])
    other = make_user()
    other_t = api.token(other)
    theirs = api.evidence(other_t, api.create_case(other_t)["id"])
    with app.app_context():
        db.session.execute(text("DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='tracora_rls_probe') "
                                "THEN CREATE ROLE tracora_rls_probe NOLOGIN; END IF; END $$"))
        apply_hardening("tracora_rls_probe")

        def visible(user_id, global_read="off"):
            db.session.execute(text("SET LOCAL ROLE tracora_rls_probe"))
            db.session.execute(text("SELECT set_config('app.user_id', :u, true), set_config('app.global_read', :g, true)"),
                               {"u": user_id, "g": global_read})
            ids = {str(r[0]) for r in db.session.execute(text("SELECT id FROM evidence"))}
            custody = db.session.execute(text("SELECT count(*) FROM chain_of_custody")).scalar()
            updated = db.session.execute(text("UPDATE evidence SET description = 'rls' WHERE id = :i"), {"i": theirs["id"]}).rowcount
            db.session.rollback()
            return ids, custody, updated

        ids, custody, updated = visible(str(investigator.id))
        assert mine["id"] in ids and theirs["id"] not in ids and custody >= 1 and updated == 0
        ids, _, updated = visible(str(other.id))
        assert theirs["id"] in ids and mine["id"] not in ids and updated == 1
        ids, custody, _ = visible("")
        assert ids == set() and custody == 0  # no identity -> deny by default
        ids, _, _ = visible("", "on")
        assert {mine["id"], theirs["id"]} <= ids  # global read (auditor/supervisor oversight)


def test_api_documentation_covers_every_route(app):
    """Documentation drift guard: every registered endpoint must be documented."""
    import os
    import re
    from conftest import BACKEND_DIR
    with open(os.path.join(BACKEND_DIR, "docs", "API_DOCUMENTATION.md"), encoding="utf-8") as handle:
        docs = handle.read()
    undocumented = []
    for rule in app.url_map.iter_rules():
        if not rule.rule.startswith("/api/"):
            continue
        path = re.sub(r"<uuid:(\w+)>", r"{\1}", rule.rule.removeprefix("/api/v1"))
        for method in rule.methods - {"HEAD", "OPTIONS"}:
            if f"`{method} {path}`" not in docs:
                undocumented.append(f"{method} {path}")
    assert undocumented == []
