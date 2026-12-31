import pytest


@pytest.fixture()
def activity(api, investigator, make_user):
    token = api.token(investigator)
    case = api.create_case(token, priority="critical")
    ev = api.evidence(token, case["id"])
    api.post(f"/evidence/{ev['id']}/verify", token)
    return token, case, ev


def test_new_user_sees_nothing_of_other_investigations(api, activity, make_user):
    newcomer = make_user()
    data = api.get("/dashboard", api.token(newcomer)).get_json()["data"]
    assert data["scope"] == "member_cases"
    assert data["cases"]["total"] == 0 and data["evidence"]["total"] == 0 and data["investigation_summaries"] == []
    case_ids = {a["case_id"] for a in data["recent_activities"] if a["case_id"]}
    assert activity[1]["id"] not in case_ids


def test_member_dashboard_counts(api, activity, investigator):
    token, case, ev = activity
    data = api.get("/dashboard", token).get_json()["data"]
    assert data["cases"]["by_status"]["open"] >= 1 and data["cases"]["by_priority"]["critical"] >= 1
    assert data["evidence"]["by_status"]["verified"] >= 1 and data["evidence"]["in_my_custody"] >= 1
    assert data["evidence"]["total_size_bytes"] >= ev["size_bytes"]
    summary = next(s for s in data["investigation_summaries"] if s["case_id"] == case["id"])
    assert summary["evidence_count"] >= 1 and summary["pending_transfers"] == 0
    types = [a["event_type"] for a in data["recent_activities"]]
    assert "evidence.integrity_verified" in types and all(a["category"] != "security" for a in data["recent_activities"])
    assert data["investigator_activity"]["last_30_days"] and data["investigator_activity"]["top_actors"] == []


def test_pending_items_counters(api, activity, make_user):
    token, case, ev = activity
    peer = make_user()
    inv = api.post(f"/cases/{case['id']}/invitations", token, {"user_id": str(peer.id)}).get_json()["data"]
    assert api.get("/dashboard", api.token(peer)).get_json()["data"]["pending"]["case_invitations"] == 1
    api.post(f"/invitations/{inv['id']}/accept", api.token(peer))
    api.post(f"/evidence/{ev['id']}/transfers", token, {"to_user_id": str(peer.id), "reason": "please analyse"})
    pending = api.get("/dashboard", api.token(peer)).get_json()["data"]["pending"]
    assert pending["transfers_awaiting_my_response"] == 1 and pending["case_invitations"] == 0


def test_auditor_has_organisation_wide_view(api, activity, auditor):
    api.post("/auth/login", json={"email": "ghost@example.test", "password": "Wrong!Passw0rd#1"})
    data = api.get("/dashboard", api.token(auditor)).get_json()["data"]
    assert data["scope"] == "organisation" and data["cases"]["total"] >= 1
    assert any(s["case_id"] == activity[1]["id"] for s in data["investigation_summaries"])
    assert data["investigator_activity"]["top_actors"]
    assert any(e["outcome"] != "success" for e in data["security_events"])


def test_admin_sees_aggregates_but_no_case_details(api, activity, admin):
    data = api.get("/dashboard", api.token(admin)).get_json()["data"]
    assert data["scope"] == "organisation" and data["cases"]["total"] >= 1
    assert data["investigation_summaries"] == []  # admin has no case access
    assert not any(a["case_id"] == activity[1]["id"] for a in data["recent_activities"])
    assert data["security_events"] is not None


def test_security_events_limited_to_own_account_for_investigators(api, investigator, make_user):
    other = make_user()
    api.post("/auth/login", json={"email": other.email, "password": "Wrong!Passw0rd#1"})
    api.post("/auth/login", json={"email": investigator.email, "password": "Wrong!Passw0rd#1"})
    events = api.get("/dashboard", api.token(investigator)).get_json()["data"]["security_events"]
    assert events and all(e["actor_id"] == str(investigator.id) for e in events)


def test_dashboard_requires_authentication(api):
    assert api.get("/dashboard").status_code == 401
