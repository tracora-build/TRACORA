import uuid

import pytest
from conftest import run_concurrently


@pytest.fixture()
def team(api, investigator, make_user):
    lead = api.token(investigator)
    case = api.create_case(lead)
    ev = api.evidence(lead, case["id"])
    bob, carol = make_user(name="Bob Receiver"), make_user(name="Carol Other")
    api.add_member(lead, case["id"], bob, "investigator")
    api.add_member(lead, case["id"], carol, "investigator")
    return {"lead": lead, "lead_user": investigator, "case": case, "ev": ev, "bob": bob, "carol": carol,
            "bob_t": api.token(bob), "carol_t": api.token(carol)}


def _offer(api, t, to, reason="Handing over for analysis", token=None):
    return api.post(f"/evidence/{t['ev']['id']}/transfers", token or t["lead"], {"to_user_id": str(to.id), "reason": reason})


def _custodian(api, t):
    return api.get(f"/evidence/{t['ev']['id']}", t["lead"]).get_json()["data"]["current_custodian"]["id"]


def test_push_transfer_accept(api, team):
    r = _offer(api, team, team["bob"])
    assert r.status_code == 201
    tr = r.get_json()["data"]
    assert tr["status"] == "pending" and tr["kind"] == "push" and tr["responder_id"] == str(team["bob"].id)
    assert _custodian(api, team) == str(team["lead_user"].id)  # unchanged until accepted
    assert api.post(f"/transfers/{tr['id']}/accept", team["lead"]).status_code == 404  # initiator cannot self-accept
    assert api.post(f"/transfers/{tr['id']}/accept", team["carol_t"]).status_code == 404
    r = api.post(f"/transfers/{tr['id']}/accept", team["bob_t"], {"note": "received"})
    assert r.status_code == 200 and r.get_json()["data"]["status"] == "accepted"
    assert _custodian(api, team) == str(team["bob"].id)
    items = api.get(f"/evidence/{team['ev']['id']}/custody", team["lead"]).get_json()["data"]["items"]
    assert [i["action"] for i in items] == ["acquired", "transfer_requested", "transfer_accepted"]
    accepted = items[-1]
    assert accepted["previous_state"]["custodian_id"] == str(team["lead_user"].id)
    assert accepted["new_state"]["custodian_id"] == str(team["bob"].id) and accepted["transfer_id"] == tr["id"]
    assert api.get(f"/evidence/{team['ev']['id']}/custody/verify", team["lead"]).get_json()["data"]["valid"]
    assert api.post(f"/transfers/{tr['id']}/accept", team["bob_t"]).status_code == 409


def test_reject_keeps_custody(api, team):
    tr = _offer(api, team, team["bob"]).get_json()["data"]
    r = api.post(f"/transfers/{tr['id']}/reject", team["bob_t"], {"note": "not qualified"})
    assert r.status_code == 200 and r.get_json()["data"]["status"] == "rejected"
    assert _custodian(api, team) == str(team["lead_user"].id)
    assert _offer(api, team, team["carol"]).status_code == 201  # a new transfer may now be created
    history = api.get(f"/evidence/{team['ev']['id']}/transfers", team["lead"]).get_json()["data"]["items"]
    assert [h["status"] for h in history] == ["pending", "rejected"]


def test_only_custodian_can_offer(api, team):
    r = _offer(api, team, team["carol"], token=team["bob_t"])
    assert r.status_code == 403 and r.get_json()["code"] == "not_custodian"


def test_recipient_validation(api, team, make_user):
    outsider = make_user()
    assert _offer(api, team, outsider).get_json()["code"] == "invalid_recipient"
    assert _offer(api, team, team["lead_user"]).get_json()["code"] == "already_custodian"
    observer = make_user()
    api.add_member(team["lead"], team["case"]["id"], observer, "observer")
    assert _offer(api, team, observer).get_json()["code"] == "invalid_recipient"
    assert api.post(f"/evidence/{team['ev']['id']}/transfers", team["lead"], {"to_user_id": "nope", "reason": "xx yy"}).status_code == 422


def test_pull_request_flow(api, team):
    r = api.post(f"/evidence/{team['ev']['id']}/transfer-requests", team["bob_t"], {"reason": "I need the image"})
    assert r.status_code == 201
    tr = r.get_json()["data"]
    assert tr["kind"] == "pull" and tr["responder_id"] == str(team["lead_user"].id)
    assert api.post(f"/transfers/{tr['id']}/accept", team["bob_t"]).status_code == 404  # requester cannot approve
    incoming = api.get("/transfers?direction=incoming&status=pending", team["lead"]).get_json()["data"]["items"]
    assert [i["id"] for i in incoming] == [tr["id"]]
    assert api.post(f"/transfers/{tr['id']}/accept", team["lead"]).status_code == 200
    assert _custodian(api, team) == str(team["bob"].id)
    assert api.post(f"/evidence/{team['ev']['id']}/transfer-requests", team["bob_t"], {"reason": "again please"}).status_code == 409


def test_cancel_by_initiator_only(api, team):
    tr = _offer(api, team, team["bob"]).get_json()["data"]
    assert api.post(f"/transfers/{tr['id']}/cancel", team["bob_t"]).status_code == 404
    assert api.post(f"/transfers/{tr['id']}/cancel", team["lead"]).get_json()["data"]["status"] == "cancelled"
    assert api.post(f"/transfers/{tr['id']}/accept", team["bob_t"]).status_code == 409
    last = api.get(f"/evidence/{team['ev']['id']}/custody", team["lead"]).get_json()["data"]["items"][-1]
    assert last["action"] == "transfer_cancelled"


def test_pending_transfer_blocks_duplicates_and_closing(api, team):
    tr = _offer(api, team, team["bob"]).get_json()["data"]
    assert _offer(api, team, team["carol"]).get_json()["code"] == "transfer_pending"
    r = api.post(f"/cases/{team['case']['id']}/close", team["lead"], {"reason": "closing the case"})
    assert r.status_code == 409 and r.get_json()["code"] == "pending_transfers"
    api.post(f"/transfers/{tr['id']}/reject", team["bob_t"])
    assert api.post(f"/cases/{team['case']['id']}/close", team["lead"], {"reason": "closing the case"}).status_code == 200


def test_expired_transfer(api, app, team):
    tr = _offer(api, team, team["bob"]).get_json()["data"]
    from datetime import timedelta
    from app.extensions import db
    from app.models import EvidenceTransfer
    from app.utils.security import utcnow
    with app.app_context():
        db.session.get(EvidenceTransfer, uuid.UUID(tr["id"])).expires_at = utcnow() - timedelta(hours=1)
        db.session.commit()
    r = api.post(f"/transfers/{tr['id']}/accept", team["bob_t"])
    assert r.status_code == 409 and r.get_json()["code"] == "transfer_expired"
    assert _custodian(api, team) == str(team["lead_user"].id)
    assert _offer(api, team, team["carol"]).status_code == 201


def test_member_holding_evidence_cannot_be_removed(api, team):
    tr = _offer(api, team, team["bob"]).get_json()["data"]
    api.post(f"/transfers/{tr['id']}/accept", team["bob_t"])
    r = api.delete(f"/cases/{team['case']['id']}/members/{team['bob'].id}", team["lead"])
    assert r.status_code == 409 and r.get_json()["code"] == "member_holds_evidence"


def test_quarantined_evidence_not_transferable(api, team):
    api.patch(f"/evidence/{team['ev']['id']}/status", team["lead"], {"status": "quarantined", "reason": "suspected malware"})
    assert _offer(api, team, team["bob"]).get_json()["code"] == "evidence_not_transferable"


def test_transfer_listing_directions(api, team):
    tr = _offer(api, team, team["bob"]).get_json()["data"]
    out = api.get("/transfers?direction=outgoing", team["lead"]).get_json()["data"]["items"]
    inc = api.get("/transfers?direction=incoming", team["bob_t"]).get_json()["data"]["items"]
    assert tr["id"] in [t["id"] for t in out] and tr["id"] in [t["id"] for t in inc]
    assert api.get("/transfers?direction=incoming", team["carol_t"]).get_json()["data"]["pagination"]["total"] == 0


@pytest.mark.concurrency
def test_concurrent_offers_only_one_wins(api, app, team):
    def offer(to, token):
        return lambda client: client.post(f"/api/v1/evidence/{team['ev']['id']}/transfers", headers={"Authorization": f"Bearer {token}"},
                                          json={"to_user_id": str(to.id), "reason": "concurrent offer"}).status_code
    results = run_concurrently(app, [offer(team["bob"], team["lead"]), offer(team["carol"], team["lead"]),
                                     offer(team["bob"], team["lead"])])
    assert sorted(results) == [201, 409, 409], results
    items = api.get(f"/evidence/{team['ev']['id']}/transfers", team["lead"]).get_json()["data"]["items"]
    assert [i["status"] for i in items].count("pending") == 1


@pytest.mark.concurrency
def test_concurrent_accept_applies_once(api, app, team):
    tr = _offer(api, team, team["bob"]).get_json()["data"]
    results = run_concurrently(app, [
        lambda c: c.post(f"/api/v1/transfers/{tr['id']}/accept", headers={"Authorization": f"Bearer {team['bob_t']}"}).status_code
        for _ in range(4)])
    assert sorted(results) == [200, 409, 409, 409], results
    items = api.get(f"/evidence/{team['ev']['id']}/custody", team["lead"]).get_json()["data"]["items"]
    assert [i["action"] for i in items].count("transfer_accepted") == 1
    assert api.get(f"/evidence/{team['ev']['id']}/custody/verify", team["lead"]).get_json()["data"]["valid"]


@pytest.mark.concurrency
def test_concurrent_accept_and_cancel_are_consistent(api, app, team):
    tr = _offer(api, team, team["bob"]).get_json()["data"]
    results = run_concurrently(app, [
        lambda c: c.post(f"/api/v1/transfers/{tr['id']}/accept", headers={"Authorization": f"Bearer {team['bob_t']}"}).status_code,
        lambda c: c.post(f"/api/v1/transfers/{tr['id']}/cancel", headers={"Authorization": f"Bearer {team['lead']}"}).status_code])
    assert sorted(results) == [200, 409], results
    final = api.get(f"/evidence/{team['ev']['id']}/transfers", team["lead"]).get_json()["data"]["items"][0]["status"]
    expected_owner = team["bob"].id if final == "accepted" else team["lead_user"].id
    assert _custodian(api, team) == str(expected_owner)
