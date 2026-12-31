import uuid


def test_create_and_read_own_profile(api, investigator):
    token = api.token(investigator)
    assert api.get("/investigators/me", token).status_code == 404
    r = api.put("/investigators/me", token, {"department": "Cyber Crime", "specialization": "Memory forensics",
                                              "phone": "+1 555 0100", "bio": "Ten years of DFIR."})
    assert r.status_code == 200
    data = api.get("/investigators/me", token).get_json()["data"]
    assert data["department"] == "Cyber Crime" and data["clearance_level"] == "standard"
    assert data["badge_number"] is None


def test_cannot_self_assign_badge_or_clearance(api, investigator):
    token = api.token(investigator)
    for payload in ({"badge_number": "B-1"}, {"clearance_level": "top_secret"}, {"user_id": str(uuid.uuid4())}):
        r = api.put("/investigators/me", token, payload)
        assert r.status_code == 422
    assert api.patch(f"/investigators/{investigator.id}", token, {"clearance_level": "top_secret"}).status_code == 403


def test_search_filters(api, make_user):
    a, b = make_user(name="Searchable Alice"), make_user(name="Searchable Bob")
    ta, tb = api.token(a), api.token(b)
    tag = uuid.uuid4().hex[:8]
    api.put("/investigators/me", ta, {"department": f"Lab-{tag}", "specialization": "Mobile", "is_available": True})
    api.put("/investigators/me", tb, {"department": f"Lab-{tag}", "specialization": "Network", "is_available": False})
    r = api.get(f"/investigators?department=Lab-{tag}", ta).get_json()["data"]
    assert r["pagination"]["total"] == 2
    r = api.get(f"/investigators?department=Lab-{tag}&available=true", ta).get_json()["data"]
    assert [i["full_name"] for i in r["items"]] == ["Searchable Alice"]
    r = api.get(f"/investigators?q=Bob&specialization=Network&department=Lab-{tag}", ta).get_json()["data"]
    assert r["pagination"]["total"] == 1
    assert api.get("/investigators?q=%27%20OR%201%3D1%20--", ta).get_json()["data"]["pagination"]["total"] == 0


def test_search_excludes_deactivated_users(api, admin, make_user):
    gone = make_user(name="Deactivated Dana")
    api.put("/investigators/me", api.token(gone), {"department": "X"})
    api.patch(f"/users/{gone.id}/status", api.token(admin), {"is_active": False})
    viewer = api.token(make_user())
    assert api.get("/investigators?q=Deactivated%20Dana", viewer).get_json()["data"]["pagination"]["total"] == 0


def test_supervisor_manages_badge_and_clearance(api, supervisor, investigator):
    api.put("/investigators/me", api.token(investigator), {"department": "Forensics"})
    token = api.token(supervisor)
    badge = f"B-{uuid.uuid4().hex[:6]}"
    r = api.patch(f"/investigators/{investigator.id}", token, {"badge_number": badge, "clearance_level": "elevated"})
    assert r.status_code == 200 and r.get_json()["data"]["badge_number"] == badge
    assert api.patch(f"/investigators/{investigator.id}", token, {"clearance_level": "galactic"}).status_code == 422


def test_duplicate_badge_conflict(api, supervisor, make_user):
    one, two = make_user(), make_user()
    token = api.token(supervisor)
    badge = f"D-{uuid.uuid4().hex[:6]}"
    assert api.patch(f"/investigators/{one.id}", token, {"badge_number": badge}).status_code == 200
    r = api.patch(f"/investigators/{two.id}", token, {"badge_number": badge})
    assert r.status_code == 409 and r.get_json()["code"] == "badge_number_taken"


def test_assignments_visibility(api, investigator, make_user, supervisor):
    token = api.token(investigator)
    case = api.create_case(token)
    mine = api.get(f"/investigators/{investigator.id}/assignments", token).get_json()["data"]["items"]
    assert any(a["case_id"] == case["id"] and a["role"] == "lead" for a in mine)
    other = make_user()
    assert api.get(f"/investigators/{investigator.id}/assignments", api.token(other)).status_code == 403
    assert api.get(f"/investigators/{investigator.id}/assignments", api.token(supervisor)).status_code == 200
