import uuid

import pytest
from conftest import PDF_BYTES


@pytest.fixture()
def scene(api, investigator, make_user):
    token = api.token(investigator)
    case = api.create_case(token, title="Ransomware incident", description="Encrypted file server")
    e1 = api.evidence(token, case["id"], title="Server image", content=PDF_BYTES + b"one")
    e2 = api.evidence(token, case["id"], title="Firewall log", content=b"deny tcp 1.2.3.4\n", filename="fw.log", mime="text/plain")
    helper = make_user(name="Helper Hank")
    api.add_member(token, case["id"], helper, "investigator")
    tr = api.post(f"/evidence/{e1['id']}/transfers", token, {"to_user_id": str(helper.id), "reason": "analysis handover"}).get_json()["data"]
    api.post(f"/transfers/{tr['id']}/accept", api.token(helper))
    return token, case, e1, e2, helper


def _pdf(api, token, case_id, query=""):
    return api.get(f"/cases/{case_id}/report.pdf{query}", token)


def test_pdf_generation_and_headers(api, scene):
    token, case, e1, e2, _ = scene
    r = _pdf(api, token, case["id"])
    assert r.status_code == 200 and r.mimetype == "application/pdf" and r.data.startswith(b"%PDF-")
    assert len(r.data) > 3000 and r.data.rstrip().endswith(b"%%EOF")
    assert case["case_number"] in r.headers["Content-Disposition"]
    assert len(r.headers["X-Report-Content-SHA256"]) == 64 and r.headers["X-Report-Signature"]


def test_report_data_contents(app, api, scene, investigator):
    token, case, e1, e2, helper = scene
    from app.extensions import db
    from app.models import User
    from app.services import report_service
    with app.app_context():
        user = db.session.get(User, investigator.id)
        data = report_service.build_report_data(user, uuid.UUID(case["id"]), verify=True)
    assert data["case"]["title"] == "Ransomware incident" and data["case"]["case_number"] == case["case_number"]
    assert {i["name"] for i in data["investigators"]} >= {"Helper Hank"}
    by_title = {e["title"]: e for e in data["evidence"]}
    assert by_title["Server image"]["sha256"] == e1["sha256"] and by_title["Firewall log"]["sha256"] == e2["sha256"]
    image = by_title["Server image"]
    assert image["integrity"]["ok"] is True and image["integrity"]["source"] == "live_verification"
    assert image["custodian"] == "Helper Hank" and image["custody_chain_valid"] is True
    assert [c["action"] for c in image["custody"]][:3] == ["acquired", "transfer_requested", "transfer_accepted"]
    assert data["summary"] == {"evidence_count": 2, "integrity_failures": 0, "unverified": 0, "live_verification": True}


def test_report_reports_integrity_failure(api, app, storage, scene):
    token, case, e1, e2, _ = scene
    from app.extensions import db
    from app.models import Evidence
    with app.app_context():
        path = db.session.get(Evidence, uuid.UUID(e2["id"])).storage_path
    storage.objects[path] = (b"altered after acquisition", "text/plain")
    assert _pdf(api, token, case["id"]).status_code == 200
    assert api.get(f"/evidence/{e2['id']}", token).get_json()["data"]["status"] == "integrity_failed"
    actions = [c["action"] for c in api.get(f"/evidence/{e2['id']}/custody", token).get_json()["data"]["items"]]
    assert actions[-1] == "integrity_failed"


def test_seal_verification(api, scene):
    token, case, *_ = scene
    r = _pdf(api, token, case["id"], "?verify=false")
    seal = {"content_sha256": r.headers["X-Report-Content-SHA256"], "key_id": r.headers["X-Report-Signature-Key-Id"],
            "signature": r.headers["X-Report-Signature"]}
    assert api.post("/reports/verify", token, seal).get_json()["data"]["valid"] is True
    assert api.post("/reports/verify", token, {**seal, "content_sha256": "0" * 64}).get_json()["data"]["valid"] is False
    assert api.post("/reports/verify", token, {**seal, "key_id": "unknown"}).get_json()["data"]["valid"] is False
    assert api.post("/reports/verify", token, {**seal, "signature": "AAAA"}).get_json()["data"]["valid"] is False
    assert api.post("/reports/verify", token, {"content_sha256": "short"}).status_code == 422


def test_report_authorisation(api, scene, make_user, auditor, admin):
    token, case, *_ = scene
    assert api.get(f"/cases/{case['id']}/report.pdf").status_code == 401
    assert _pdf(api, api.token(make_user()), case["id"]).status_code == 404
    assert _pdf(api, api.token(admin), case["id"]).status_code == 403  # admin: no reports:generate, no case access
    observer = make_user()
    api.add_member(token, case["id"], observer, "observer")
    assert _pdf(api, api.token(observer), case["id"]).status_code == 403
    reviewer = make_user()
    api.add_member(token, case["id"], reviewer, "reviewer")
    assert _pdf(api, api.token(reviewer), case["id"]).status_code == 200


def test_auditor_report_does_not_modify_custody(api, scene, auditor):
    token, case, e1, e2, _ = scene
    before = api.get(f"/evidence/{e2['id']}/custody", token).get_json()["data"]["pagination"]["total"]
    r = _pdf(api, api.token(auditor), case["id"])
    assert r.status_code == 200
    after = api.get(f"/evidence/{e2['id']}/custody", token).get_json()["data"]["pagination"]["total"]
    assert before == after  # read-only oversight: no live verification writes


def test_report_generation_is_audited(api, scene, admin):
    token, case, *_ = scene
    r = _pdf(api, token, case["id"])
    events = api.get(f"/audit/logs?event_type=report.generated&case_id={case['id']}", api.token(admin)).get_json()["data"]["items"]
    assert events and events[0]["details"]["content_sha256"] == r.headers["X-Report-Content-SHA256"]
    assert events[0]["details"]["evidence_count"] == 2


def test_empty_case_report(api, investigator):
    token = api.token(investigator)
    case = api.create_case(token)
    r = _pdf(api, token, case["id"])
    assert r.status_code == 200 and r.data.startswith(b"%PDF-")
