import uuid

from conftest import PASSWORD


def test_me_and_profile_update(api, investigator):
    token = api.token(investigator)
    me = api.get("/users/me", token).get_json()["data"]
    assert me["email"] == investigator.email and "investigators:read" in me["permissions"]
    r = api.patch("/users/me", token, {"full_name": "Renamed Person"})
    assert r.status_code == 200 and r.get_json()["data"]["full_name"] == "Renamed Person"


def test_mass_assignment_blocked_on_profile(api, investigator):
    token = api.token(investigator)
    for field, value in (("role", "admin"), ("is_active", True), ("email_verified", True), ("id", str(uuid.uuid4()))):
        r = api.patch("/users/me", token, {field: value})
        assert r.status_code == 422 and field in r.get_json()["details"]
    assert api.get("/users/me", token).get_json()["data"]["role"] == "investigator"


def test_admin_can_list_and_filter_users(api, admin, investigator):
    token = api.token(admin)
    r = api.get(f"/users?q={investigator.email}&role=investigator", token)
    assert r.status_code == 200
    data = r.get_json()["data"]
    assert data["pagination"]["total"] == 1 and data["items"][0]["email"] == investigator.email
    assert "password_hash" not in str(data)
    assert api.get("/users?sort=-email&per_page=2", token).status_code == 200
    assert api.get("/users?sort=password_hash", token).status_code == 422
    assert api.get("/users?per_page=1000", token).status_code == 422


def test_investigator_cannot_manage_users(api, investigator, make_user):
    token = api.token(investigator)
    other = make_user()
    assert api.get("/users", token).status_code == 403
    assert api.get(f"/users/{other.id}", token).status_code == 403
    assert api.patch(f"/users/{other.id}/status", token, {"is_active": False}).status_code == 403
    assert api.get("/roles", token).status_code == 403


def test_admin_deactivates_and_reactivates_user(api, admin, make_user):
    target = make_user()
    target_tokens = api.login(target)
    token = api.token(admin)
    r = api.patch(f"/users/{target.id}/status", token, {"is_active": False, "reason": "left the unit"})
    assert r.status_code == 200 and r.get_json()["data"]["is_active"] is False
    assert api.get("/users/me", target_tokens["access_token"]).status_code == 401  # sessions revoked
    assert api.post("/auth/login", json={"email": target.email, "password": target.password}).status_code == 403
    assert api.patch(f"/users/{target.id}/status", token, {"is_active": True}).status_code == 200
    assert api.post("/auth/login", json={"email": target.email, "password": target.password}).status_code == 200


def test_admin_cannot_deactivate_self_or_activate_unverified(api, admin, make_user):
    token = api.token(admin)
    assert api.patch(f"/users/{admin.id}/status", token, {"is_active": False}).status_code == 403
    unverified = make_user(active=False, verified=False)
    r = api.patch(f"/users/{unverified.id}/status", token, {"is_active": True})
    assert r.status_code == 409 and r.get_json()["code"] == "email_not_verified"


def test_role_change_rules(api, admin, make_user):
    target = make_user()
    token = api.token(admin)
    api.step_up(token, admin)
    assert api.patch(f"/users/{admin.id}/role", token, {"role": "investigator"}).status_code == 403  # self
    assert api.patch(f"/users/{target.id}/role", token, {"role": "root"}).status_code == 422
    r = api.patch(f"/users/{target.id}/role", token, {"role": "supervisor"})
    assert r.status_code == 200 and r.get_json()["data"]["role"] == "supervisor"


def test_roles_and_permissions_listing(api, admin):
    token = api.token(admin)
    roles = api.get("/roles", token).get_json()["data"]["items"]
    assert {r["name"] for r in roles} == {"admin", "supervisor", "investigator", "auditor"}
    admin_role = next(r for r in roles if r["name"] == "admin")
    assert "cases:read_all" not in admin_role["permissions"]  # least privilege: admin has no case access
    assert api.get("/permissions", token).status_code == 200


def test_admin_activation_required_mode(api, outbox, app, admin):
    app.config["REQUIRE_ADMIN_ACTIVATION"] = True
    try:
        email = f"pending.{uuid.uuid4().hex[:8]}@example.test"
        api.post("/auth/register", json={"email": email, "password": PASSWORD, "full_name": "Pending User"})
        token = outbox[-1]["body"].split("verify-email?token=")[1].split()[0]
        r = api.post("/auth/verify-email", json={"token": token})
        assert r.get_json()["data"]["account_active"] is False
        assert api.post("/auth/login", json={"email": email, "password": PASSWORD}).get_json()["code"] == "account_inactive"
        admin_token = api.token(admin)
        listing = api.get(f"/users?q={email}", admin_token).get_json()["data"]["items"]
        assert api.patch(f"/users/{listing[0]['id']}/status", admin_token, {"is_active": True}).status_code == 200
        assert api.post("/auth/login", json={"email": email, "password": PASSWORD}).status_code == 200
    finally:
        app.config["REQUIRE_ADMIN_ACTIVATION"] = False
