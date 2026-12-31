import hashlib
import uuid

import pytest
from conftest import PDF_BYTES


def _row(app, evidence_id):
    from app.extensions import db
    from app.models import Evidence
    with app.app_context():
        e = db.session.get(Evidence, uuid.UUID(evidence_id))
        return {"path": e.storage_path, "bucket": e.storage_bucket, "scan": e.scan_status}


def _setup(api, investigator):
    token = api.token(investigator)
    return token, api.create_case(token)


def test_upload_hashes_stores_and_records_custody(api, app, storage, investigator):
    token, case = _setup(api, investigator)
    content = PDF_BYTES + uuid.uuid4().hex.encode()
    r = api.upload(token, case["id"], content=content, title="Laptop disk", source_device="Dell XPS 13",
                   acquisition_tool="FTK Imager", tool_version="4.7", collected_at="2025-03-01T09:30:00Z")
    assert r.status_code == 201
    ev = r.get_json()["data"]
    assert ev["sha256"] == hashlib.sha256(content).hexdigest() and ev["size_bytes"] == len(content)
    assert ev["status"] == "acquired" and ev["current_custodian"]["id"] == str(investigator.id)
    assert ev["metadata"]["source_device"] == "Dell XPS 13" and ev["metadata"]["collected_at"].startswith("2025-03-01")
    assert ev["content_type"] == "application/pdf" and ev["scan_status"] == "clean"
    row = _row(app, ev["id"])
    assert row["bucket"] == "evidence-vault" and storage.objects[row["path"]][0] == content
    assert row["path"].startswith(f"cases/{case['id']}/{ev['id']}/")
    assert "storage_path" not in ev  # storage layout is never exposed to clients
    custody = api.get(f"/evidence/{ev['id']}/custody", token).get_json()["data"]["items"]
    assert [c["action"] for c in custody] == ["acquired"] and custody[0]["hash_info"]["sha256"] == ev["sha256"]


def test_upload_requires_file_and_multipart(api, investigator):
    token, case = _setup(api, investigator)
    r = api.post(f"/cases/{case['id']}/acquisitions", token, data={"title": "x"}, content_type="multipart/form-data")
    assert r.status_code == 422 and "file" in r.get_json()["details"]
    r = api.post(f"/cases/{case['id']}/acquisitions", token, {"title": "json not allowed"})
    assert r.status_code == 415


@pytest.mark.parametrize("name,mime,content,code", [
    ("malware.exe", "application/octet-stream", b"MZ\x90\x00", "unsupported_file_type"),
    ("script.php", "text/plain", b"<?php ?>", "unsupported_file_type"),
    ("doc.pdf", "image/png", PDF_BYTES, "mime_mismatch"),
    ("fake.pdf", "application/pdf", b"this is not a pdf", "content_mismatch"),
    ("fake.png", "image/png", PDF_BYTES, "content_mismatch"),
    ("notes.txt", "text/plain", b"abc\x00def", "content_mismatch"),
    ("notes2.txt", "text/plain", b"\xff\xfe\xfa invalid utf8", "content_mismatch"),
])
def test_file_validation_rejections(api, investigator, name, mime, content, code):
    token, case = _setup(api, investigator)
    r = api.upload(token, case["id"], name, content, mime)
    assert r.status_code in (415, 422) and r.get_json()["code"] == code


def test_empty_file_rejected(api, investigator):
    token, case = _setup(api, investigator)
    assert api.upload(token, case["id"], "empty.txt", b"", "text/plain").status_code == 422


def test_size_limits(api, app, investigator):
    token, case = _setup(api, investigator)
    limit = app.config["MAX_UPLOAD_BYTES"]
    r = api.upload(token, case["id"], "big.bin", b"\x01" * (limit + 1), "application/octet-stream")
    assert r.status_code == 413 and r.get_json()["code"] == "payload_too_large"
    r = api.upload(token, case["id"], "huge.bin", b"\x01" * (limit + 2 * 1024 * 1024), "application/octet-stream")
    assert r.status_code == 413  # rejected by the framework body limit before reaching the service
    ok = api.upload(token, case["id"], "exact.bin", b"\x02" * limit, "application/octet-stream")
    assert ok.status_code == 201


def test_filename_sanitisation_blocks_traversal(api, app, investigator):
    token, case = _setup(api, investigator)
    r = api.upload(token, case["id"], "../../etc/pa ssw$d.pdf", PDF_BYTES + b"traversal")
    assert r.status_code == 201
    ev = r.get_json()["data"]
    assert ".." not in ev["original_filename"] and "/" not in ev["original_filename"]
    path = _row(app, ev["id"])["path"]
    assert ".." not in path and path.count("/") == 3 and path.endswith("pa_ssw_d.pdf")


def test_duplicate_evidence_rejected(api, investigator):
    token, case = _setup(api, investigator)
    content = PDF_BYTES + b"dup"
    first = api.upload(token, case["id"], content=content).get_json()["data"]
    r = api.upload(token, case["id"], "other-name.pdf", content)
    assert r.status_code == 409 and r.get_json()["details"]["evidence_id"] == first["id"]
    other_case = api.create_case(token)
    assert api.upload(token, other_case["id"], content=content).status_code == 201  # per-case uniqueness


def test_malware_detected_not_stored(api, app, storage, investigator):
    from app.services.malware_scan_service import EICAR_SIGNATURE
    token, case = _setup(api, investigator)
    before = len(storage.objects)
    r = api.upload(token, case["id"], "eicar.txt", b"hello " + EICAR_SIGNATURE, "text/plain")
    assert r.status_code == 422 and r.get_json()["code"] == "malware_detected"
    assert len(storage.objects) == before
    assert api.get(f"/cases/{case['id']}/evidence", token).get_json()["data"]["pagination"]["total"] == 0


def test_unknown_form_fields_rejected(api, investigator):
    token, case = _setup(api, investigator)
    r = api.upload(token, case["id"], sha256="a" * 64, status="verified", current_custodian_id=str(uuid.uuid4()))
    assert r.status_code == 422 and {"sha256", "status", "current_custodian_id"} <= set(r.get_json()["details"])


def test_upload_authorisation(api, investigator, make_user, auditor, supervisor):
    token, case = _setup(api, investigator)
    stranger = api.token(make_user())
    assert api.upload(stranger, case["id"]).status_code == 404
    observer = make_user()
    api.add_member(token, case["id"], observer, "observer")
    assert api.upload(api.token(observer), case["id"]).status_code == 403
    reviewer = make_user()
    api.add_member(token, case["id"], reviewer, "reviewer")
    assert api.upload(api.token(reviewer), case["id"]).status_code == 403
    assert api.upload(api.token(auditor), case["id"]).status_code == 403  # no evidence:acquire permission
    assert api.upload(api.token(supervisor), case["id"]).status_code == 403  # oversight only, not a member


def test_storage_outage_leaves_no_trace(api, app, storage, investigator):
    from app.models import Evidence
    token, case = _setup(api, investigator)
    storage.fail_uploads = True
    r = api.upload(token, case["id"], content=PDF_BYTES + b"outage")
    assert r.status_code == 502 and r.get_json()["code"] == "storage_error"
    storage.fail_uploads = False
    with app.app_context():
        assert Evidence.query.filter_by(case_id=uuid.UUID(case["id"])).count() == 0


def test_upload_verification_detects_corruption(api, storage, investigator, monkeypatch):
    token, case = _setup(api, investigator)
    monkeypatch.setattr(storage, "download", lambda path: b"corrupted in transit")
    before = len(storage.objects)
    r = api.upload(token, case["id"], content=PDF_BYTES + b"verify-me")
    assert r.status_code == 502 and r.get_json()["code"] == "upload_verification_failed"
    assert len(storage.objects) == before  # object removed again


def test_db_failure_after_upload_cleans_up_object(api, app, storage, investigator, monkeypatch):
    from app.services import custody_service
    token, case = _setup(api, investigator)
    before = len(storage.objects)
    monkeypatch.setattr(custody_service, "record_event", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("db down")))
    r = api.upload(token, case["id"], content=PDF_BYTES + b"db-fail")
    assert r.status_code == 500 and "db down" not in r.get_data(as_text=True)
    assert len(storage.objects) == before


def test_orphan_is_tracked_and_cleaned_up(api, app, storage, investigator, monkeypatch):
    from app.models import StorageObject
    from app.services import custody_service, storage_service
    token, case = _setup(api, investigator)
    storage.fail_deletes = True
    with monkeypatch.context() as m:
        m.setattr(custody_service, "record_event", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
        assert api.upload(token, case["id"], content=PDF_BYTES + b"orphan").status_code == 500
    with app.app_context():
        orphans = StorageObject.query.filter_by(state="orphaned").all()
        assert orphans and all(o.path in storage.objects for o in orphans)
        paths = [o.path for o in orphans]
    storage.fail_deletes = False
    with app.app_context():
        result = storage_service.cleanup_orphans()
        assert result["deleted"] >= len(paths) and result["failed"] == 0
    assert not any(p in storage.objects for p in paths)


def test_derivative_preserves_original(api, app, storage, investigator):
    token, case = _setup(api, investigator)
    original = api.evidence(token, case["id"], title="Original image")
    derived_content = b"a,b,c\n1,2,3\n"
    r = api.post(f"/evidence/{original['id']}/derivatives", token,
                 data={"file": (__import__("io").BytesIO(derived_content), "extract.csv", "text/csv"),
                       "derivation_note": "CSV extracted from original"}, content_type="multipart/form-data")
    assert r.status_code == 201
    derived = r.get_json()["data"]
    assert derived["is_derivative"] and derived["parent_id"] == original["id"] and derived["id"] != original["id"]
    again = api.get(f"/evidence/{original['id']}", token).get_json()["data"]
    assert again["sha256"] == original["sha256"] and again["status"] == original["status"]
    assert storage.objects[_row(app, original["id"])["path"]][0] != derived_content
    parent_custody = api.get(f"/evidence/{original['id']}/custody", token).get_json()["data"]["items"]
    assert [c["action"] for c in parent_custody] == ["acquired", "derivative_created"]
    listed = api.get(f"/evidence/{original['id']}/derivatives", token).get_json()["data"]["items"]
    assert [d["id"] for d in listed] == [derived["id"]]


def test_derivative_rules(api, investigator):
    token, case = _setup(api, investigator)
    original = api.evidence(token, case["id"], content=PDF_BYTES + b"orig-rules")
    import io
    same = api.post(f"/evidence/{original['id']}/derivatives", token,
                    data={"file": (io.BytesIO(PDF_BYTES + b"orig-rules"), "copy.pdf", "application/pdf"),
                          "derivation_note": "identical copy"}, content_type="multipart/form-data")
    assert same.status_code == 422
    missing_note = api.post(f"/evidence/{original['id']}/derivatives", token,
                            data={"file": (io.BytesIO(b"x,y\n"), "d.csv", "text/csv")}, content_type="multipart/form-data")
    assert missing_note.status_code == 422 and "derivation_note" in missing_note.get_json()["details"]


# ---------------------------------------------------------------- ClamAV integration (fake clamd server)
def _fake_clamd(reply: bytes):
    import socket
    import struct
    import threading
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(5)

    def serve():
        while True:
            try:
                conn, _ = server.accept()
            except OSError:
                return
            with conn:
                buf = b""
                while not buf.startswith(b"zINSTREAM\0"):
                    buf += conn.recv(4096)
                buf = buf[len(b"zINSTREAM\0"):]
                while True:
                    while len(buf) < 4:
                        buf += conn.recv(65536)
                    size = struct.unpack("!I", buf[:4])[0]
                    buf = buf[4:]
                    if size == 0:
                        break
                    while len(buf) < size:
                        buf += conn.recv(65536)
                    buf = buf[size:]
                conn.sendall(reply)

    threading.Thread(target=serve, daemon=True).start()
    return server, server.getsockname()[1]


@pytest.fixture()
def clamav_mode(app):
    saved = {k: app.config[k] for k in ("MALWARE_SCAN_MODE", "CLAMAV_PORT", "MALWARE_SCAN_FAIL_CLOSED")}
    app.config["MALWARE_SCAN_MODE"] = "clamav"
    yield app
    app.config.update(saved)


def test_clamav_clean_and_infected(api, investigator, clamav_mode):
    token, case = _setup(api, investigator)
    server, port = _fake_clamd(b"stream: OK\0")
    clamav_mode.config["CLAMAV_PORT"] = port
    try:
        r = api.upload(token, case["id"], content=PDF_BYTES + b"clean-via-clamav")
        assert r.status_code == 201 and r.get_json()["data"]["scan_status"] == "clean"
    finally:
        server.close()
    server, port = _fake_clamd(b"stream: Win.Test.EICAR_HDB-1 FOUND\0")
    clamav_mode.config["CLAMAV_PORT"] = port
    try:
        r = api.upload(token, case["id"], content=PDF_BYTES + b"infected-via-clamav")
        assert r.status_code == 422 and r.get_json()["details"]["signature"] == "Win.Test.EICAR_HDB-1"
    finally:
        server.close()


def test_clamav_unreachable_fails_closed_or_open(api, investigator, clamav_mode):
    import socket
    token, case = _setup(api, investigator)
    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()  # nothing listens on this port
    clamav_mode.config["CLAMAV_PORT"] = port
    r = api.upload(token, case["id"], content=PDF_BYTES + b"scanner-down")
    assert r.status_code == 503 and r.get_json()["code"] == "malware_scanner_unavailable"
    clamav_mode.config["MALWARE_SCAN_FAIL_CLOSED"] = False
    r = api.upload(token, case["id"], content=PDF_BYTES + b"scanner-down-open")
    assert r.status_code == 201 and r.get_json()["data"]["scan_status"] == "error"


def test_smtp_email_backend(app):
    from unittest.mock import MagicMock, patch
    from app.services import email_service
    with app.app_context():
        app.config.update(EMAIL_BACKEND="smtp", SMTP_HOST="smtp.test", SMTP_USERNAME="u", SMTP_PASSWORD="p")
        try:
            with patch("smtplib.SMTP") as smtp:
                client = smtp.return_value.__enter__.return_value
                assert email_service.send_email("a@example.test", "Hi", "Body") is True
                client.starttls.assert_called_once()
                client.login.assert_called_once_with("u", "p")
                assert client.send_message.call_args.args[0]["To"] == "a@example.test"
            with patch("smtplib.SMTP", side_effect=OSError("down")):
                assert email_service.send_email("a@example.test", "Hi", "Body") is False
        finally:
            app.config.update(EMAIL_BACKEND="memory", SMTP_HOST="", SMTP_USERNAME="", SMTP_PASSWORD="")
