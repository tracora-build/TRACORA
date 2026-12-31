import time
import uuid

import pytest
from conftest import PASSWORD


def _register(api, email=None, password=PASSWORD):
    email = email or f"new.{uuid.uuid4().hex[:8]}@example.test"
    r = api.post("/auth/register", json={"email": email, "password": password, "full_name": "New Person"})
    return email, r


def _token_from_outbox(outbox, email, marker):
    mail = [m for m in outbox if m["to"] == email][-1]
    return mail["body"].split(f"{marker}?token=")[1].split()[0]


def test_register_verify_and_login(api, outbox):
    email, r = _register(api)
    assert r.status_code == 202 and r.get_json()["status"] == "success"
    # cannot log in before verification
    assert api.post("/auth/login", json={"email": email, "password": PASSWORD}).get_json()["code"] == "email_not_verified"
    token = _token_from_outbox(outbox, email, "verify-email")
    r = api.post("/auth/verify-email", json={"token": token})
    assert r.status_code == 200 and r.get_json()["data"]["account_active"] is True
    # token is single use
    assert api.post("/auth/verify-email", json={"token": token}).status_code == 422
    r = api.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200
    data = r.get_json()["data"]
    assert data["token_type"] == "Bearer" and data["user"]["role"] == "investigator"
    assert "password_hash" not in str(data)


def test_register_duplicate_is_indistinguishable(api, outbox, investigator):
    _, first = _register(api)
    _, dup = _register(api, email=investigator.email)
    assert dup.status_code == first.status_code == 202
    assert dup.get_json()["message"] == first.get_json()["message"]


def test_register_weak_password_rejected(api):
    _, r = _register(api, password="short")
    assert r.status_code == 422 and r.get_json()["code"] == "validation_error"
    assert "password" in r.get_json()["details"]


def test_register_cannot_choose_role(api):
    r = api.post("/auth/register", json={"email": "x@example.test", "password": PASSWORD, "full_name": "X Y",
                                         "role": "admin"})
    assert r.status_code == 422 and "role" in r.get_json()["details"]


def test_login_wrong_password_and_unknown_user_same_response(api, investigator):
    bad = api.post("/auth/login", json={"email": investigator.email, "password": "Wrong!Passw0rd#9"})
    unknown = api.post("/auth/login", json={"email": "nobody@example.test", "password": "Wrong!Passw0rd#9"})
    assert bad.status_code == unknown.status_code == 401
    assert bad.get_json()["message"] == unknown.get_json()["message"]
    assert bad.get_json()["code"] == unknown.get_json()["code"] == "invalid_credentials"


def test_inactive_account_cannot_login(api, make_user):
    user = make_user(active=False)
    r = api.post("/auth/login", json={"email": user.email, "password": user.password})
    assert r.status_code == 403 and r.get_json()["code"] == "account_inactive"


def test_brute_force_lockout(api, make_user, app):
    user = make_user()
    for _ in range(app.config["LOGIN_MAX_FAILURES"]):
        assert api.post("/auth/login", json={"email": user.email, "password": "Nope!Nope#1234"}).status_code == 401
    # even the correct password is refused while locked, with the same generic error
    r = api.post("/auth/login", json={"email": user.email, "password": user.password})
    assert r.status_code == 401 and r.get_json()["code"] == "invalid_credentials"
    with app.app_context():
        from app.extensions import db
        from app.models import User
        u = db.session.get(User, user.id)
        u.locked_until = None  # simulate lock expiry
        db.session.commit()
    assert api.post("/auth/login", json={"email": user.email, "password": user.password}).status_code == 200


def test_me_requires_authentication(api):
    r = api.get("/users/me")
    assert r.status_code == 401 and r.get_json()["status"] == "error"
    assert api.get("/users/me", "garbage.token.value").status_code == 401


def test_refresh_rotation_and_reuse_detection(api, investigator):
    tokens = api.login(investigator)
    r1 = api.post("/auth/refresh", tokens["refresh_token"])
    assert r1.status_code == 200
    new = r1.get_json()["data"]
    assert new["refresh_token"] != tokens["refresh_token"]
    # the access token of the same session still works
    assert api.get("/users/me", new["access_token"]).status_code == 200
    # replaying the OLD refresh token = theft signal: everything is revoked
    reuse = api.post("/auth/refresh", tokens["refresh_token"])
    assert reuse.status_code == 401 and reuse.get_json()["code"] == "refresh_token_reuse"
    assert api.get("/users/me", new["access_token"]).status_code == 401
    assert api.post("/auth/refresh", new["refresh_token"]).status_code == 401


def test_access_token_cannot_be_used_to_refresh_and_vice_versa(api, investigator):
    tokens = api.login(investigator)
    assert api.post("/auth/refresh", tokens["access_token"]).status_code == 401
    assert api.get("/users/me", tokens["refresh_token"]).status_code == 401


def test_logout_revokes_session(api, investigator):
    tokens = api.login(investigator)
    assert api.post("/auth/logout", tokens["access_token"]).status_code == 200
    assert api.get("/users/me", tokens["access_token"]).status_code == 401
    assert api.post("/auth/refresh", tokens["refresh_token"]).status_code == 401


def test_session_listing_and_revocation(api, investigator):
    a, b = api.login(investigator), api.login(investigator)
    sessions = api.get("/auth/sessions", a["access_token"]).get_json()["data"]["items"]
    assert len(sessions) >= 2 and any(s["current"] for s in sessions)
    assert api.delete(f"/auth/sessions/{b['session_id']}", a["access_token"]).status_code == 200
    assert api.get("/users/me", b["access_token"]).status_code == 401
    assert api.get("/users/me", a["access_token"]).status_code == 200


def test_cannot_revoke_someone_elses_session(api, investigator, make_user):
    other = make_user()
    victim = api.login(other)
    r = api.delete(f"/auth/sessions/{victim['session_id']}", api.token(investigator))
    assert r.status_code == 404
    assert api.get("/users/me", victim["access_token"]).status_code == 200


def test_logout_all(api, investigator):
    a, b = api.login(investigator), api.login(investigator)
    assert api.post("/auth/logout-all", a["access_token"]).status_code == 200
    assert api.get("/users/me", b["access_token"]).status_code == 401


def test_password_change(api, investigator):
    other_session = api.login(investigator)
    token = api.token(investigator)
    r = api.post("/auth/password/change", token, {"current_password": "Bad!Current#1", "new_password": "N3w!Passw0rd#xyz"})
    assert r.status_code == 401
    r = api.post("/auth/password/change", token, {"current_password": PASSWORD, "new_password": PASSWORD})
    assert r.status_code == 422
    r = api.post("/auth/password/change", token, {"current_password": PASSWORD, "new_password": "N3w!Passw0rd#xyz"})
    assert r.status_code == 200
    assert api.get("/users/me", other_session["access_token"]).status_code == 401  # other sessions revoked
    assert api.get("/users/me", token).status_code == 200  # current survives
    assert api.post("/auth/login", json={"email": investigator.email, "password": PASSWORD}).status_code == 401
    assert api.post("/auth/login", json={"email": investigator.email, "password": "N3w!Passw0rd#xyz"}).status_code == 200


def test_password_reset_flow(api, investigator, outbox):
    session = api.login(investigator)
    r = api.post("/auth/password/forgot", json={"email": investigator.email})
    r2 = api.post("/auth/password/forgot", json={"email": "ghost@example.test"})
    assert r.status_code == r2.status_code == 202 and r.get_json()["message"] == r2.get_json()["message"]
    token = _token_from_outbox(outbox, investigator.email, "reset-password")
    assert api.post("/auth/password/reset", json={"token": token, "new_password": "weak"}).status_code == 422
    assert api.post("/auth/password/reset", json={"token": token, "new_password": "R3set!Passw0rd#abc"}).status_code == 200
    assert api.post("/auth/password/reset", json={"token": token, "new_password": "R3set!Passw0rd#abd"}).status_code == 422
    assert api.get("/users/me", session["access_token"]).status_code == 401
    assert api.post("/auth/login", json={"email": investigator.email, "password": "R3set!Passw0rd#abc"}).status_code == 200


def test_expired_reset_token_rejected(api, investigator, outbox, app):
    api.post("/auth/password/forgot", json={"email": investigator.email})
    token = _token_from_outbox(outbox, investigator.email, "reset-password")
    with app.app_context():
        from datetime import timedelta
        from app.extensions import db
        from app.models import PasswordReset
        from app.utils.security import utcnow
        for rec in PasswordReset.query.filter_by(user_id=investigator.id):
            rec.expires_at = utcnow() - timedelta(minutes=1)
        db.session.commit()
    assert api.post("/auth/password/reset", json={"token": token, "new_password": "R3set!Passw0rd#abc"}).status_code == 422


def test_step_up_required_and_granted(api, admin, make_user):
    target = make_user()
    token = api.token(admin)
    r = api.patch(f"/users/{target.id}/role", token, {"role": "auditor"})
    assert r.status_code == 403 and r.get_json()["code"] == "step_up_required"
    assert api.post("/auth/step-up", token, {"password": "wrong"}).status_code == 401
    api.step_up(token, admin)
    assert api.patch(f"/users/{target.id}/role", token, {"role": "auditor"}).status_code == 200


def test_token_expiry(api, investigator, app):
    from datetime import timedelta
    old = app.config["JWT_ACCESS_TOKEN_EXPIRES"]
    app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(seconds=1)
    try:
        token = api.token(investigator)
    finally:
        app.config["JWT_ACCESS_TOKEN_EXPIRES"] = old
    time.sleep(2.2)
    r = api.get("/users/me", token)
    assert r.status_code == 401 and r.get_json()["code"] == "token_expired"


def test_error_envelope_consistency(api):
    r = api.post("/auth/login", json={"email": "bad"})
    body = r.get_json()
    assert r.status_code == 422 and set(body) >= {"status", "code", "message", "details"}
    assert body["details"]["email"]
    r = api.post("/auth/login", data="not json", content_type="application/json")
    assert r.status_code == 422 and r.get_json()["status"] == "error"
    assert api.get("/does-not-exist").get_json()["code"] == "not_found"
