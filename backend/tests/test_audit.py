import copy
import importlib.util
import os
import uuid

import pytest
from conftest import BACKEND_DIR, run_concurrently
from sqlalchemy import text

_spec = importlib.util.spec_from_file_location("verify_audit_export", os.path.join(BACKEND_DIR, "scripts", "verify_audit_export.py"))
verifier = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(verifier)


def _events(api, token, **params):
    q = "&".join(f"{k}={v}" for k, v in params.items())
    return api.get(f"/audit/logs?{q}&per_page=100", token).get_json()["data"]["items"]


def test_authentication_events_are_recorded(api, admin, investigator):
    api.post("/auth/login", json={"email": investigator.email, "password": "Wrong!Passw0rd#1"})
    api.login(investigator)
    items = _events(api, api.token(admin), actor_id=investigator.id)
    pairs = {(i["event_type"], i["outcome"]) for i in items}
    assert ("auth.login_failed", "failure") in pairs and ("auth.login_succeeded", "success") in pairs
    failed = next(i for i in items if i["event_type"] == "auth.login_failed")
    assert failed["ip_address"] and failed["request_id"] and "password" not in str(failed["details"]).lower().replace("bad_password", "")


def test_business_events_cover_case_evidence_investigator(api, admin, investigator):
    token = api.token(investigator)
    api.put("/investigators/me", token, {"department": "DFIR"})
    case = api.create_case(token)
    ev = api.evidence(token, case["id"])
    api.post(f"/evidence/{ev['id']}/verify", token)
    types = {i["event_type"] for i in _events(api, api.token(admin), actor_id=investigator.id)}
    assert {"investigator.profile_created", "case.created", "evidence.acquired", "evidence.integrity_verified"} <= types
    by_case = _events(api, api.token(admin), case_id=case["id"])
    assert {"case.created", "evidence.acquired"} <= {i["event_type"] for i in by_case}


def test_audit_access_control_and_denials_are_audited(api, admin, auditor, investigator):
    assert api.get("/audit/logs", api.token(investigator)).status_code == 403
    assert api.get("/audit/verify", api.token(investigator)).status_code == 403
    assert api.post("/audit/checkpoints", api.token(auditor)).status_code == 403  # auditors verify, they don't write
    assert api.get("/audit/logs", api.token(auditor)).status_code == 200
    denied = _events(api, api.token(admin), actor_id=investigator.id, outcome="denied")
    assert any(d["event_type"] == "authz.permission_denied" for d in denied)
    assert api.get("/audit/logs?category=nonsense", api.token(admin)).status_code == 422
    assert api.get("/audit/logs?actor_id=abc", api.token(admin)).status_code == 422


def test_idor_attempts_are_audited(api, admin, investigator, make_user):
    case = api.create_case(api.token(investigator))
    intruder = make_user()
    api.get(f"/cases/{case['id']}", api.token(intruder))
    items = _events(api, api.token(admin), actor_id=intruder.id, outcome="denied")
    assert [i["event_type"] for i in items] == ["authz.case_access_denied"] and items[0]["case_id"] == case["id"]


def test_chain_verifies_and_links(api, admin):
    result = api.get("/audit/verify", api.token(admin)).get_json()["data"]
    assert result["valid"] and result["entries_checked"] > 0 and not result["errors"]
    items = api.get("/audit/logs?per_page=5", api.token(admin)).get_json()["data"]["items"]
    for newer, older in zip(items, items[1:]):
        assert newer["prev_hash"] == older["entry_hash"]


def test_checkpoint_create_list_and_verify(api, admin, app):
    token = api.token(admin)
    r = api.post("/audit/checkpoints", token)
    cp = r.get_json()["data"]
    assert r.status_code == 201 and cp["key_id"] and len(cp["chain_hash"]) == 64
    assert app.extensions["tracora_signing"].verify(cp["key_id"], f"tracora-audit-checkpoint-v1|{cp['last_log_id']}|{cp['entries_count']}|{cp['chain_hash']}".encode(), cp["signature"])
    assert cp["id"] in [c["id"] for c in api.get("/audit/checkpoints", token).get_json()["data"]["items"]]
    assert api.get("/audit/verify", token).get_json()["data"]["valid"]


def test_database_blocks_audit_mutation(api, app, admin):
    from app.extensions import db
    api.post("/audit/checkpoints", api.token(admin))
    for stmt in ("UPDATE audit_logs SET outcome = 'success'", "DELETE FROM audit_logs", "TRUNCATE audit_logs",
                 "UPDATE audit_checkpoints SET key_id = 'x'", "DELETE FROM audit_checkpoints", "TRUNCATE audit_checkpoints"):
        with app.app_context():
            with pytest.raises(Exception, match="append-only"):
                db.session.execute(text(stmt))
                db.session.commit()
            db.session.rollback()


def test_tampering_with_trigger_disabled_is_detected(api, app, admin):
    """Simulates a privileged attacker; all damage is rolled back at the end of the test."""
    from app.extensions import db
    from app.services import audit_service
    api.post("/audit/checkpoints", api.token(admin))
    with app.app_context():
        assert audit_service.verify_chain()["valid"]
        db.session.execute(text("ALTER TABLE audit_logs DISABLE TRIGGER trg_audit_logs_immutable"))
        victim = db.session.execute(text("SELECT id FROM audit_logs ORDER BY id DESC OFFSET 3 LIMIT 1")).scalar()
        db.session.execute(text("UPDATE audit_logs SET details = '{\"forged\": true}'::jsonb WHERE id = :i"), {"i": victim})
        result = audit_service.verify_chain()
        assert not result["valid"] and {"entry_id": victim, "error": "entry_hash_mismatch"} in result["errors"]
        db.session.rollback()
        assert audit_service.verify_chain()["valid"]  # rollback restored integrity


def test_deleting_audit_history_is_detected_by_checkpoint(api, app, admin):
    from app.extensions import db
    from app.services import audit_service
    api.post("/audit/checkpoints", api.token(admin))
    with app.app_context():
        db.session.execute(text("ALTER TABLE audit_logs DISABLE TRIGGER trg_audit_logs_immutable"))
        cp_entry = db.session.execute(text("SELECT last_log_id FROM audit_checkpoints ORDER BY id DESC LIMIT 1")).scalar()
        db.session.execute(text("DELETE FROM audit_logs WHERE id = :i"), {"i": cp_entry})
        errors = {e["error"] for e in audit_service.verify_chain()["errors"]}
        assert {"checkpoint_entry_missing", "broken_link"} <= errors
        db.session.rollback()


def test_forged_checkpoint_signature_detected(api, app, admin):
    from app.extensions import db
    from app.services import audit_service
    api.post("/audit/checkpoints", api.token(admin))
    with app.app_context():
        db.session.execute(text("ALTER TABLE audit_checkpoints DISABLE TRIGGER trg_audit_checkpoints_immutable"))
        db.session.execute(text("UPDATE audit_checkpoints SET chain_hash = repeat('b', 64) WHERE id = (SELECT max(id) FROM audit_checkpoints)"))
        errors = {e["error"] for e in audit_service.verify_chain()["errors"]}
        assert "invalid_signature" in errors and "checkpoint_hash_mismatch" in errors
        db.session.rollback()


def test_signed_export_requires_step_up_and_verifies_offline(api, app, admin, investigator):
    api.login(investigator)
    token = api.token(admin)
    assert api.get("/audit/export", token).get_json()["code"] == "step_up_required"
    api.step_up(token, admin)
    api.post("/audit/checkpoints", token)
    r = api.get("/audit/export?limit=200", token)
    bundle = r.get_json()["data"]
    assert r.status_code == 200 and bundle["entries"] and bundle["export_signature"]["algorithm"] == "Ed25519"
    trusted = app.extensions["tracora_signing"].public_keys()
    ok, errors = verifier.verify_bundle(bundle, trusted)
    assert ok, errors

    forged = copy.deepcopy(bundle)
    forged["entries"][1]["details"] = {"forged": True}
    ok, errors = verifier.verify_bundle(forged, trusted)
    assert not ok and any("signature" in e for e in errors) and any("hash mismatch" in e for e in errors)

    removed = copy.deepcopy(bundle)
    del removed["entries"][2]
    ok, errors = verifier.verify_bundle(removed, trusted)
    assert not ok and any("broken chain link" in e for e in errors)

    from app.utils.signing import SigningKeyRing, generate_private_key_b64
    other_ring = SigningKeyRing("k:" + generate_private_key_b64())
    wrong = {bundle["export_signature"]["key_id"]: next(iter(other_ring.public_keys().values()))}
    ok, errors = verifier.verify_bundle(bundle, wrong)
    assert not ok


def test_partial_export_is_anchored(api, app, admin):
    token = api.token(admin)
    api.step_up(token, admin)
    full = api.get("/audit/export?limit=50", token).get_json()["data"]
    start = full["entries"][3]["id"]
    part = api.get(f"/audit/export?from_id={start}&limit=5", token).get_json()["data"]
    ok, errors = verifier.verify_bundle(part, app.extensions["tracora_signing"].public_keys())
    assert ok, errors and len(part["entries"]) == 5
    assert api.get("/audit/export?limit=abc", token).status_code == 422


def test_secrets_are_redacted_in_audit_details(app):
    from app.extensions import db
    from app.models import AuditLog
    from app.services import audit_service
    with app.app_context():
        entry = audit_service.record("test.redaction", category="system", commit=True, details={
            "password": "hunter2", "nested": {"token": "abc", "keep": 1}, "list": [{"otp": "123456"}]})
        saved = db.session.get(AuditLog, entry.id)
        assert saved.details == {"password": "[REDACTED]", "nested": {"token": "[REDACTED]", "keep": 1},
                                 "list": [{"otp": "[REDACTED]"}]}


@pytest.mark.concurrency
def test_concurrent_audit_writes_keep_chain_linear(api, app, admin):
    def attempt(i):
        return lambda client: client.post("/api/v1/auth/login", json={"email": f"ghost{i}.{uuid.uuid4().hex[:6]}@example.test",
                                                                       "password": "Wrong!Passw0rd#1"}).status_code
    results = run_concurrently(app, [attempt(i) for i in range(12)])
    assert results == [401] * 12
    result = api.get("/audit/verify", api.token(admin)).get_json()["data"]
    assert result["valid"], result["errors"]
