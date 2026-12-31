import uuid


def test_create_and_get_case(api, investigator):
    token = api.token(investigator)
    case = api.create_case(token, priority="high")
    assert case["case_number"].startswith("TRC-") and case["my_role"] == "lead" and case["status"] == "open"
    got = api.get(f"/cases/{case['id']}", token).get_json()["data"]
    assert got["id"] == case["id"] and "case:close" in got["my_capabilities"]


def test_case_validation_and_mass_assignment(api, investigator):
    token = api.token(investigator)
    assert api.post("/cases", token, {"title": "ab"}).status_code == 422
    assert api.post("/cases", token, {"title": "Valid title", "priority": "urgent"}).status_code == 422
    r = api.post("/cases", token, {"title": "Valid title", "status": "closed", "created_by": str(uuid.uuid4())})
    assert r.status_code == 422 and {"status", "created_by"} <= set(r.get_json()["details"])


def test_auditor_cannot_create_cases(api, auditor):
    assert api.post("/cases", api.token(auditor), {"title": "Not allowed"}).status_code == 403


def test_unrelated_user_gets_404_not_403(api, investigator, make_user):
    case = api.create_case(api.token(investigator))
    stranger = api.token(make_user())
    cid = case["id"]
    for method, url in (("get", f"/cases/{cid}"), ("get", f"/cases/{cid}/members"), ("get", f"/cases/{cid}/activity"),
                        ("get", f"/cases/{cid}/evidence"), ("get", f"/cases/{cid}/custody"),
                        ("get", f"/cases/{cid}/invitations")):
        assert getattr(api, method)(url, stranger).status_code == 404, url
    assert api.patch(f"/cases/{cid}", stranger, {"title": "hijacked"}).status_code == 404
    assert api.post(f"/cases/{cid}/close", stranger, {"reason": "nope nope"}).status_code == 404
    assert api.get(f"/cases/{uuid.uuid4()}", stranger).status_code == 404  # indistinguishable


def test_case_list_is_scoped_to_membership(api, investigator, make_user):
    mine = api.create_case(api.token(investigator), title="Mine only")
    other_user = make_user()
    ids = [c["id"] for c in api.get("/cases", api.token(other_user)).get_json()["data"]["items"]]
    assert mine["id"] not in ids
    assert api.get("/cases?scope=all", api.token(other_user)).status_code == 403


def test_auditor_and_supervisor_read_only_oversight(api, investigator, auditor, supervisor):
    case = api.create_case(api.token(investigator))
    for viewer in (auditor, supervisor):
        token = api.token(viewer)
        r = api.get(f"/cases/{case['id']}", token)
        assert r.status_code == 200 and r.get_json()["data"]["my_role"] is None
        assert case["id"] in [c["id"] for c in api.get("/cases?scope=all&per_page=100&sort=-created_at", token).get_json()["data"]["items"]]
        assert api.patch(f"/cases/{case['id']}", token, {"title": "tampered"}).status_code == 403
        assert api.get(f"/cases/{case['id']}/evidence", token).status_code == 200


def test_admin_has_no_case_access(api, investigator, admin):
    case = api.create_case(api.token(investigator))
    assert api.get(f"/cases/{case['id']}", api.token(admin)).status_code == 404


def test_update_filter_and_sort(api, investigator):
    token = api.token(investigator)
    tag = uuid.uuid4().hex[:8]
    c1 = api.create_case(token, title=f"Alpha {tag}", priority="low")
    api.create_case(token, title=f"Beta {tag}", priority="critical")
    r = api.patch(f"/cases/{c1['id']}", token, {"title": f"Alpha2 {tag}", "status": "under_review"})
    assert r.status_code == 200 and r.get_json()["data"]["status"] == "under_review"
    assert api.patch(f"/cases/{c1['id']}", token, {"status": "closed"}).status_code == 422
    items = api.get(f"/cases?q={tag}&sort=title", token).get_json()["data"]["items"]
    assert [i["title"] for i in items] == [f"Alpha2 {tag}", f"Beta {tag}"]
    items = api.get(f"/cases?q={tag}&priority=critical", token).get_json()["data"]["items"]
    assert len(items) == 1
    assert api.get("/cases?sort=nonsense", token).status_code == 422
    assert api.get("/cases?status=bogus", token).status_code == 422


def test_close_and_archive_lifecycle(api, investigator):
    token = api.token(investigator)
    case = api.create_case(token)
    cid = case["id"]
    assert api.post(f"/cases/{cid}/archive", token).status_code == 403  # step-up first
    api.step_up(token, investigator)
    assert api.post(f"/cases/{cid}/archive", token).status_code == 409  # not closed yet
    assert api.post(f"/cases/{cid}/close", token, {}).status_code == 422
    r = api.post(f"/cases/{cid}/close", token, {"reason": "Investigation concluded"})
    assert r.status_code == 200 and r.get_json()["data"]["status"] == "closed"
    assert api.post(f"/cases/{cid}/close", token, {"reason": "again please"}).status_code == 409
    r = api.patch(f"/cases/{cid}", token, {"title": "Edit after close"})
    assert r.status_code == 409 and r.get_json()["code"] == "case_not_writable"
    assert api.upload(token, cid).status_code == 409
    assert api.post(f"/cases/{cid}/archive", token).get_json()["data"]["status"] == "archived"
    assert api.get(f"/cases/{cid}", token).status_code == 200  # still readable


def test_invitation_flow(api, investigator, make_user):
    lead, guest = api.token(investigator), make_user()
    case = api.create_case(lead)
    r = api.post(f"/cases/{case['id']}/invitations", lead, {"user_id": str(guest.id), "role": "reviewer", "message": "join us"})
    assert r.status_code == 201
    inv = r.get_json()["data"]
    assert api.post(f"/cases/{case['id']}/invitations", lead, {"user_id": str(guest.id)}).status_code == 409
    gtoken = api.token(guest)
    assert api.get(f"/cases/{case['id']}", gtoken).status_code == 404  # not yet a member
    pending = api.get("/invitations", gtoken).get_json()["data"]["items"]
    assert [i["id"] for i in pending] == [inv["id"]]
    assert api.post(f"/invitations/{inv['id']}/accept", lead).status_code == 404  # only the invitee
    assert api.post(f"/invitations/{inv['id']}/accept", gtoken).status_code == 200
    assert api.post(f"/invitations/{inv['id']}/accept", gtoken).status_code == 409
    got = api.get(f"/cases/{case['id']}", gtoken).get_json()["data"]
    assert got["my_role"] == "reviewer" and "case:update" not in got["my_capabilities"]
    assert api.post(f"/cases/{case['id']}/invitations", gtoken, {"user_id": str(uuid.uuid4())}).status_code == 403


def test_invitation_reject_revoke_and_expiry(api, investigator, make_user, app):
    lead = api.token(investigator)
    case = api.create_case(lead)
    g1, g2, g3 = make_user(), make_user(), make_user()
    i1 = api.post(f"/cases/{case['id']}/invitations", lead, {"user_id": str(g1.id)}).get_json()["data"]
    assert api.post(f"/invitations/{i1['id']}/reject", api.token(g1)).get_json()["data"]["status"] == "rejected"
    assert api.get(f"/cases/{case['id']}", api.token(g1)).status_code == 404
    i2 = api.post(f"/cases/{case['id']}/invitations", lead, {"user_id": str(g2.id)}).get_json()["data"]
    assert api.delete(f"/cases/{case['id']}/invitations/{i2['id']}", lead).status_code == 200
    assert api.post(f"/invitations/{i2['id']}/accept", api.token(g2)).status_code == 409
    i3 = api.post(f"/cases/{case['id']}/invitations", lead, {"user_id": str(g3.id)}).get_json()["data"]
    with app.app_context():
        from datetime import timedelta
        from app.extensions import db
        from app.models import CaseInvitation
        from app.utils.security import utcnow
        db.session.get(CaseInvitation, uuid.UUID(i3["id"])).expires_at = utcnow() - timedelta(days=1)
        db.session.commit()
    r = api.post(f"/invitations/{i3['id']}/accept", api.token(g3))
    assert r.status_code == 409 and r.get_json()["code"] == "invitation_expired"


def test_member_management_and_last_lead(api, investigator, make_user):
    lead = api.token(investigator)
    case = api.create_case(lead)
    cid = case["id"]
    helper = make_user()
    api.add_member(lead, cid, helper, "investigator")
    members = api.get(f"/cases/{cid}/members", lead).get_json()["data"]["items"]
    assert {m["role"] for m in members} == {"lead", "investigator"}
    assert api.patch(f"/cases/{cid}/members/{investigator.id}", lead, {"role": "observer"}).status_code == 409  # last lead
    assert api.delete(f"/cases/{cid}/members/{investigator.id}", lead).status_code == 409
    assert api.patch(f"/cases/{cid}/members/{helper.id}", lead, {"role": "lead"}).status_code == 200
    assert api.patch(f"/cases/{cid}/members/{investigator.id}", lead, {"role": "observer"}).status_code == 200
    htoken = api.token(helper)
    assert api.delete(f"/cases/{cid}/members/{investigator.id}", htoken).status_code == 200
    assert api.get(f"/cases/{cid}", lead).status_code == 404  # removed members lose access immediately


def test_member_cannot_remove_others_without_capability(api, investigator, make_user):
    lead = api.token(investigator)
    case = api.create_case(lead)
    a, b = make_user(), make_user()
    api.add_member(lead, case["id"], a, "investigator")
    api.add_member(lead, case["id"], b, "observer")
    assert api.delete(f"/cases/{case['id']}/members/{b.id}", api.token(a)).status_code == 403
    assert api.delete(f"/cases/{case['id']}/members/{a.id}", api.token(a)).status_code == 200  # may leave


def test_supervisor_direct_assignment(api, investigator, supervisor, make_user):
    case = api.create_case(api.token(investigator))
    target = make_user()
    stoken = api.token(supervisor)
    r = api.post(f"/cases/{case['id']}/assignments", stoken, {"user_id": str(target.id), "role": "investigator"})
    assert r.status_code == 201
    assert api.get(f"/cases/{case['id']}", api.token(target)).status_code == 200
    assert api.post(f"/cases/{case['id']}/assignments", api.token(investigator), {"user_id": str(target.id)}).status_code == 403
    assert api.post(f"/cases/{case['id']}/assignments", stoken, {"user_id": str(target.id)}).status_code == 409


def test_case_activity_history(api, investigator):
    token = api.token(investigator)
    case = api.create_case(token)
    api.patch(f"/cases/{case['id']}", token, {"priority": "high"})
    items = api.get(f"/cases/{case['id']}/activity", token).get_json()["data"]["items"]
    types = [i["event_type"] for i in items]
    assert types[:2] == ["case.updated", "case.created"]
    assert all("ip_address" not in i for i in items)
