import uuid
from unittest.mock import MagicMock, patch

import pytest
from conftest import PDF_BYTES
from sqlalchemy import text


def _path(app, evidence_id):
    from app.extensions import db
    from app.models import Evidence
    with app.app_context():
        return db.session.get(Evidence, uuid.UUID(evidence_id)).storage_path


@pytest.fixture()
def scene(api, investigator):
    token = api.token(investigator)
    case = api.create_case(token)
    ev = api.evidence(token, case["id"], title="Phone dump")
    return token, case, ev


def test_get_list_filter_sort(api, scene):
    token, case, ev = scene
    api.evidence(token, case["id"], title="Zebra log", content=b"log line\n", filename="z.log", mime="text/plain")
    got = api.get(f"/evidence/{ev['id']}", token).get_json()["data"]
    assert got["id"] == ev["id"] and got["my_case_role"] == "lead"
    items = api.get(f"/cases/{case['id']}/evidence?sort=title", token).get_json()["data"]["items"]
    assert [i["title"] for i in items] == ["Phone dump", "Zebra log"]
    assert len(api.get(f"/cases/{case['id']}/evidence?q=zebra", token).get_json()["data"]["items"]) == 1
    assert len(api.get(f"/cases/{case['id']}/evidence?q={ev['sha256']}", token).get_json()["data"]["items"]) == 1
    assert api.get(f"/cases/{case['id']}/evidence?status=verified", token).get_json()["data"]["pagination"]["total"] == 0
    assert api.get(f"/cases/{case['id']}/evidence?is_derivative=false", token).get_json()["data"]["pagination"]["total"] == 2


def test_idor_across_cases(api, scene, make_user):
    token, case, ev = scene
    stranger = api.token(make_user())
    other_case = api.create_case(stranger)
    for method, url in (("get", f"/evidence/{ev['id']}"), ("get", f"/evidence/{ev['id']}/download-url"),
                        ("get", f"/evidence/{ev['id']}/custody"), ("get", f"/evidence/{ev['id']}/transfers"),
                        ("get", f"/evidence/{ev['id']}/derivatives"), ("post", f"/evidence/{ev['id']}/verify")):
        assert getattr(api, method)(url, stranger).status_code == 404, url
    assert api.patch(f"/evidence/{ev['id']}", stranger, {"title": "x"}).status_code == 404
    assert api.patch(f"/evidence/{ev['id']}/status", stranger, {"status": "under_analysis", "reason": "because"}).status_code == 404
    assert api.get(f"/cases/{other_case['id']}/evidence", token).status_code == 404
    assert api.get(f"/evidence/{uuid.uuid4()}", token).status_code == 404


def test_integrity_verification_success(api, scene):
    token, case, ev = scene
    r = api.post(f"/evidence/{ev['id']}/verify", token)
    result = r.get_json()["data"]
    assert r.status_code == 200 and result["ok"] and result["actual_sha256"] == ev["sha256"]
    got = api.get(f"/evidence/{ev['id']}", token).get_json()["data"]
    assert got["status"] == "verified" and got["last_verification_ok"] is True
    actions = [c["action"] for c in api.get(f"/evidence/{ev['id']}/custody", token).get_json()["data"]["items"]]
    assert actions == ["acquired", "integrity_verified"]


def test_tampered_object_detected(api, app, storage, scene):
    token, case, ev = scene
    path = _path(app, ev["id"])
    storage.objects[path] = (PDF_BYTES + b"TAMPERED", "application/pdf")
    r = api.post(f"/evidence/{ev['id']}/verify", token)
    result = r.get_json()["data"]
    assert r.status_code == 200 and result["ok"] is False and result["actual_sha256"] != result["expected_sha256"]
    got = api.get(f"/evidence/{ev['id']}", token).get_json()["data"]
    assert got["status"] == "integrity_failed" and got["last_verification_ok"] is False
    custody = api.get(f"/evidence/{ev['id']}/custody", token).get_json()["data"]["items"]
    assert custody[-1]["action"] == "integrity_failed" and custody[-1]["verification"]["ok"] is False
    # evidence stays pinned to the recorded hash - the original hash is never "updated" to match
    assert got["sha256"] == ev["sha256"]


def test_missing_object_detected(api, app, storage, scene):
    token, case, ev = scene
    storage.objects.pop(_path(app, ev["id"]))
    result = api.post(f"/evidence/{ev['id']}/verify", token).get_json()["data"]
    assert result["ok"] is False and result["error"] == "stored_object_missing"


def test_download_url_is_authorised_short_lived_and_audited(api, app, storage, scene, make_user):
    token, case, ev = scene
    r = api.get(f"/evidence/{ev['id']}/download-url", token)
    data = r.get_json()["data"]
    assert r.status_code == 200 and data["url"].startswith("memory://evidence-vault/") and data["expires_in"] <= 300
    assert data["expires_in"] == app.config["SIGNED_URL_TTL_SECONDS"] and data["sha256"] == ev["sha256"]
    assert "service" not in data["url"].lower()
    actions = [c["action"] for c in api.get(f"/evidence/{ev['id']}/custody", token).get_json()["data"]["items"]]
    assert actions[-1] == "access_granted"
    observer = make_user()
    api.add_member(token, case["id"], observer, "observer")
    r = api.get(f"/evidence/{ev['id']}/download-url", api.token(observer))
    assert r.status_code == 403
    reviewer = make_user()
    api.add_member(token, case["id"], reviewer, "reviewer")
    assert api.get(f"/evidence/{ev['id']}/download-url", api.token(reviewer)).status_code == 200


def test_restricted_evidence_download_only_for_lead(api, scene, make_user):
    token, case, ev = scene
    worker = make_user()
    api.add_member(token, case["id"], worker, "investigator")
    r = api.patch(f"/evidence/{ev['id']}/status", token, {"status": "quarantined", "reason": "suspected malware"})
    assert r.status_code == 200
    assert api.get(f"/evidence/{ev['id']}/download-url", api.token(worker)).get_json()["code"] == "evidence_restricted"
    assert api.get(f"/evidence/{ev['id']}/download-url", token).status_code == 200  # lead may still access


def test_update_details_recorded_in_custody(api, scene):
    token, case, ev = scene
    r = api.patch(f"/evidence/{ev['id']}", token, {"title": "Renamed", "description": "More context"})
    assert r.status_code == 200 and r.get_json()["data"]["title"] == "Renamed"
    assert api.patch(f"/evidence/{ev['id']}", token, {"sha256": "a" * 64}).status_code == 422
    assert api.patch(f"/evidence/{ev['id']}", token, {"size_bytes": 1}).status_code == 422
    last = api.get(f"/evidence/{ev['id']}/custody", token).get_json()["data"]["items"][-1]
    assert last["action"] == "metadata_updated" and last["previous_state"]["title"] == "Phone dump"


def test_status_transitions(api, scene):
    token, case, ev = scene
    url = f"/evidence/{ev['id']}/status"
    assert api.patch(url, token, {"status": "verified", "reason": "skip verification"}).status_code == 422
    assert api.patch(url, token, {"status": "integrity_failed", "reason": "manual flag"}).status_code == 422
    assert api.patch(url, token, {"status": "archived", "reason": "too early"}).status_code == 403  # needs step-up
    assert api.patch(url, token, {"status": "under_analysis", "reason": "starting analysis"}).status_code == 200
    assert api.patch(url, token, {"status": "released", "reason": "premature"}).status_code == 403
    assert api.patch(url, token, {"status": "acquired", "reason": "invalid back-transition"}).status_code == 409
    api.post(f"/evidence/{ev['id']}/verify", token)  # verification never silently changes an analysis status
    assert api.get(f"/evidence/{ev['id']}", token).get_json()["data"]["status"] == "under_analysis"
    assert api.patch(url, token, {"status": "quarantined", "reason": "found suspicious"}).status_code == 200
    assert api.patch(url, token, {"status": "acquired", "reason": "released from quarantine"}).status_code == 200


def test_archive_requires_step_up_and_blocks_further_changes(api, scene, investigator):
    token, case, ev = scene
    api.post(f"/evidence/{ev['id']}/verify", token)
    url = f"/evidence/{ev['id']}/status"
    api.step_up(token, investigator)
    assert api.patch(url, token, {"status": "archived", "reason": "case concluded"}).status_code == 200
    assert api.patch(url, token, {"status": "under_analysis", "reason": "reopen?"}).status_code == 409
    assert api.patch(f"/evidence/{ev['id']}/status", token, {"status": "quarantined", "reason": "after archive"}).status_code == 409


def test_investigator_cannot_quarantine_or_archive(api, scene, make_user):
    token, case, ev = scene
    worker = make_user()
    api.add_member(token, case["id"], worker, "investigator")
    wt = api.token(worker)
    assert api.patch(f"/evidence/{ev['id']}/status", wt, {"status": "quarantined", "reason": "not my call"}).status_code == 403
    assert api.patch(f"/evidence/{ev['id']}/status", wt, {"status": "under_analysis", "reason": "analysing"}).status_code == 200


def test_database_protects_original_evidence_columns(api, app, scene):
    token, case, ev = scene
    from app.extensions import db
    for stmt in ("UPDATE evidence SET sha256 = repeat('a',64) WHERE id = :i",
                 "UPDATE evidence SET storage_path = 'other' WHERE id = :i",
                 "UPDATE evidence SET size_bytes = 1 WHERE id = :i",
                 "UPDATE evidence SET case_id = (SELECT id FROM cases WHERE id <> evidence.case_id LIMIT 1) WHERE id = :i",
                 "DELETE FROM evidence WHERE id = :i"):
        with app.app_context():
            with pytest.raises(Exception, match="immutable|append-only"):
                db.session.execute(text(stmt), {"i": ev["id"]})
                db.session.commit()
            db.session.rollback()
    with app.app_context():  # mutable operational fields are still updatable
        db.session.execute(text("UPDATE evidence SET description = 'ok' WHERE id = :i"), {"i": ev["id"]})
        db.session.commit()


def test_database_check_constraints(api, app, scene):
    token, case, ev = scene
    from app.extensions import db
    with app.app_context():
        with pytest.raises(Exception, match="ck_evidence_status"):
            db.session.execute(text("UPDATE evidence SET status = 'bogus' WHERE id = :i"), {"i": ev["id"]})
            db.session.commit()
        db.session.rollback()
        with pytest.raises(Exception, match="ck_cases_status"):
            db.session.execute(text("UPDATE cases SET status = 'bogus' WHERE id = :i"), {"i": case["id"]})
            db.session.commit()
        db.session.rollback()


# ---------------------------------------------------------------- storage backends
def test_supabase_storage_request_contract():
    from app.errors import StorageError
    from app.services.storage_service import StorageNotFound, SupabaseStorage
    storage = SupabaseStorage("https://proj.supabase.co/", "SERVICE-SECRET", "evidence-vault", 5)
    assert storage._http.headers["Authorization"] == "Bearer SERVICE-SECRET"

    ok = MagicMock(status_code=200)
    with patch.object(storage._http, "request", return_value=ok) as req:
        storage.upload("cases/a b/c.pdf", b"data", "application/pdf")
    (method, url), kwargs = req.call_args
    assert method == "POST" and url == "https://proj.supabase.co/storage/v1/object/evidence-vault/cases/a%20b/c.pdf"
    assert kwargs["headers"]["x-upsert"] == "false" and kwargs["timeout"] == 5

    signed = MagicMock(status_code=200)
    signed.json.return_value = {"signedURL": "/object/sign/evidence-vault/cases/a/c.pdf?token=abc"}
    with patch.object(storage._http, "request", return_value=signed) as req:
        url = storage.signed_url("cases/a/c.pdf", 120, "my file.pdf")
    assert req.call_args.args[1].endswith("/object/sign/evidence-vault/cases/a/c.pdf")
    assert req.call_args.kwargs["json"] == {"expiresIn": 120}
    assert url.startswith("https://proj.supabase.co/storage/v1/object/sign/") and "download=my%20file.pdf" in url
    assert "SERVICE-SECRET" not in url

    for status, exc in ((500, StorageError), (404, StorageNotFound)):
        with patch.object(storage._http, "request", return_value=MagicMock(status_code=status)):
            with pytest.raises(exc):
                storage.download("x")
    import requests
    with patch.object(storage._http, "request", side_effect=requests.ConnectionError("boom")):
        with pytest.raises(StorageError):
            storage.upload("x", b"1", "text/plain")
    private = MagicMock(status_code=200)
    private.json.return_value = {"public": False}
    with patch.object(storage._http, "request", return_value=private):
        assert storage.assert_private() is True
    private.json.return_value = {"public": True}
    with patch.object(storage._http, "request", return_value=private):
        assert storage.assert_private() is False


def test_memory_storage_refused_in_production():
    from app.services.storage_service import build_storage
    with pytest.raises(RuntimeError):
        build_storage({"STORAGE_BACKEND": "memory", "ENV_NAME": "production", "SUPABASE_BUCKET": "evidence-vault"})
