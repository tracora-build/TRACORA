"""Test fixtures.

* A dedicated PostgreSQL database (name must end with ``_test``) is dropped and recreated once per
  test session and built with the real Alembic migrations (not ``create_all``).
* Tests never touch the development/production database: ``TestingConfig`` refuses any other name.
* Every test creates uniquely named data, so tests are independent without truncating tables
  (the audit/custody tables are append-only by design).
"""
from __future__ import annotations

import io
import os
import threading
import time
import uuid
from types import SimpleNamespace
from urllib.parse import urlparse

import psycopg2
import pyotp
import pytest

os.environ["TRACORA_ENV"] = "testing"
TEST_URL = os.environ.setdefault("TEST_DATABASE_URL", "postgresql://postgres:postgres@127.0.0.1:5432/tracora_test")
PASSWORD = "Str0ng!Passw0rd#1"
BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PDF_BYTES = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def _recreate_database() -> None:
    name = urlparse(TEST_URL).path.lstrip("/")
    assert name.endswith("_test"), "refusing to recreate a database that is not a *_test database"
    admin_url = TEST_URL.rsplit("/", 1)[0] + "/postgres"
    conn = psycopg2.connect(admin_url.replace("postgresql+psycopg2://", "postgresql://"))
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname=%s AND pid<>pg_backend_pid()", (name,))
        cur.execute(f'DROP DATABASE IF EXISTS "{name}"')
        cur.execute(f'CREATE DATABASE "{name}"')
    conn.close()


@pytest.fixture(scope="session")
def app():
    _recreate_database()
    from flask_migrate import upgrade

    from app import create_app
    from app.models import seed_rbac

    application = create_app("testing")
    with application.app_context():
        upgrade(directory=os.path.join(BACKEND_DIR, "migrations"))
        seed_rbac()
        if os.getenv("TRACORA_TEST_RLS") == "1":
            # Optional mode: run the application as a NON-owner role with Row-Level Security enforced.
            from sqlalchemy import text

            from app.db_security import apply_hardening
            from app.extensions import db
            if db.session.execute(text("SELECT 1 FROM pg_roles WHERE rolname='tracora_rls_app'")).scalar():
                db.session.execute(text("DROP OWNED BY tracora_rls_app"))
            db.session.execute(text("DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='tracora_rls_app') "
                                    "THEN CREATE ROLE tracora_rls_app LOGIN PASSWORD 'rlspass'; END IF; END $$"))
            db.session.commit()
            apply_hardening("tracora_rls_app")
            db.session.remove()
            db.engine.dispose()
    if os.getenv("TRACORA_TEST_RLS") == "1":
        os.environ["TEST_DATABASE_URL"] = TEST_URL.replace("postgres:postgres@", "tracora_rls_app:rlspass@")
        os.environ["RLS_ENABLED"] = "true"
        application = create_app("testing")
    yield application


@pytest.fixture()
def storage(app):
    store = app.extensions["tracora_storage"]
    store.fail_uploads = False
    store.fail_deletes = False
    return store


@pytest.fixture()
def outbox(app):
    box = app.extensions.setdefault("tracora_outbox", [])
    box.clear()
    return box


class Api:
    def __init__(self, app):
        self.app = app
        self.client = app.test_client()

    def call(self, method, url, token=None, json=None, headers=None, **kwargs):
        hdrs = dict(headers or {})
        if token:
            hdrs["Authorization"] = f"Bearer {token}"
        response = getattr(self.client, method)(f"/api/v1{url}" if url.startswith("/") and not url.startswith("/api") else url,
                                                json=json, headers=hdrs, **kwargs)
        return response

    def get(self, url, token=None, **kw): return self.call("get", url, token, **kw)
    def post(self, url, token=None, json=None, **kw): return self.call("post", url, token, json, **kw)
    def put(self, url, token=None, json=None, **kw): return self.call("put", url, token, json, **kw)
    def patch(self, url, token=None, json=None, **kw): return self.call("patch", url, token, json, **kw)
    def delete(self, url, token=None, **kw): return self.call("delete", url, token, **kw)

    # ---------------------------------------------------------------- helpers
    def login(self, user, password=None):
        r = self.post("/auth/login", json={"email": user.email, "password": password or user.password})
        assert r.status_code == 200, r.get_json()
        return r.get_json()["data"]

    def token(self, user):
        return self.login(user)["access_token"]

    def step_up(self, token, user, code=None):
        body = {"password": user.password}
        if code:
            body["code"] = code
        r = self.post("/auth/step-up", token, body)
        assert r.status_code == 200, r.get_json()

    def create_case(self, token, title="Server intrusion", **extra):
        r = self.post("/cases", token, {"title": title, "description": "desc", **extra})
        assert r.status_code == 201, r.get_json()
        return r.get_json()["data"]

    def upload(self, token, case_id, filename="report.pdf", content=PDF_BYTES, mime="application/pdf", **fields):
        data = {"file": (io.BytesIO(content), filename, mime), **fields}
        return self.post(f"/cases/{case_id}/acquisitions", token, data=data, content_type="multipart/form-data")

    def evidence(self, token, case_id, content=None, filename="report.pdf", mime="application/pdf", **fields):
        content = content or (PDF_BYTES + uuid.uuid4().hex.encode())
        r = self.upload(token, case_id, filename, content, mime, **fields)
        assert r.status_code == 201, r.get_json()
        return r.get_json()["data"]

    def add_member(self, lead_token, case_id, user, role="investigator"):
        r = self.post(f"/cases/{case_id}/invitations", lead_token, {"user_id": str(user.id), "role": role})
        assert r.status_code == 201, r.get_json()
        inv = r.get_json()["data"]["id"]
        r = self.post(f"/invitations/{inv}/accept", self.token(user))
        assert r.status_code == 200, r.get_json()


@pytest.fixture()
def api(app):
    return Api(app)


@pytest.fixture()
def make_user(app):
    def _make(role="investigator", password=PASSWORD, active=True, verified=True, name=None):
        from app.extensions import db
        from app.models import Role, User
        from app.utils.security import hash_password, utcnow
        with app.app_context():
            role_row = Role.query.filter_by(name=role).one()
            email = f"{role}.{uuid.uuid4().hex[:10]}@example.test"
            user = User(email=email, full_name=name or f"Test {role.title()}", password_hash=hash_password(password),
                        role_id=role_row.id, is_active=active, email_verified=verified, password_changed_at=utcnow())
            db.session.add(user)
            db.session.commit()
            return SimpleNamespace(id=user.id, email=email, password=password, role=role)
    return _make


@pytest.fixture()
def investigator(make_user):
    return make_user("investigator")


@pytest.fixture()
def admin(make_user):
    return make_user("admin")


@pytest.fixture()
def auditor(make_user):
    return make_user("auditor")


@pytest.fixture()
def supervisor(make_user):
    return make_user("supervisor")


def totp_at(secret: str, offset: int = 0) -> str:
    return pyotp.TOTP(secret).at(time.time() + 30 * offset)


@pytest.fixture()
def enroll_mfa(api, app):
    """Enrol MFA for a user. Returns (secret, recovery_codes); consumed TOTP counter is ``now - 1``."""
    def _enroll(user):
        token = api.token(user)
        api.step_up(token, user)
        setup = api.post("/mfa/setup", token)
        assert setup.status_code == 201, setup.get_json()
        secret = setup.get_json()["data"]["secret"]
        confirm = api.post("/mfa/confirm", token, {"code": totp_at(secret, -1)})
        assert confirm.status_code == 200, confirm.get_json()
        return secret, confirm.get_json()["data"]["recovery_codes"]
    return _enroll


def run_concurrently(app, funcs):
    """Run callables simultaneously (barrier-synchronised). Returns their results in order."""
    barrier = threading.Barrier(len(funcs))
    results = [None] * len(funcs)

    def worker(i, fn):
        client = app.test_client()
        barrier.wait()
        results[i] = fn(client)

    threads = [threading.Thread(target=worker, args=(i, fn)) for i, fn in enumerate(funcs)]
    [t.start() for t in threads]
    [t.join(timeout=60) for t in threads]
    return results
