import pytest
from conftest import run_concurrently, totp_at


def test_full_mfa_lifecycle(api, investigator, enroll_mfa):
    secret, codes = enroll_mfa(investigator)
    assert len(codes) == 10 and len(set(codes)) == 10
    # login now demands a second factor
    r = api.post("/auth/login", json={"email": investigator.email, "password": investigator.password})
    data = r.get_json()["data"]
    assert r.status_code == 200 and data["mfa_required"] is True and "access_token" not in data
    r = api.post("/auth/login/mfa", json={"mfa_token": data["mfa_token"], "code": totp_at(secret, 0)})
    assert r.status_code == 200
    tokens = r.get_json()["data"]
    assert tokens["mfa_method"] == "totp" and tokens["user"]["mfa_enabled"] is True
    status = api.get("/mfa/status", tokens["access_token"]).get_json()["data"]
    assert status["enabled"] and status["recovery_codes_remaining"] == 10


def test_setup_requires_step_up_and_hides_nothing_after(api, investigator):
    token = api.token(investigator)
    assert api.post("/mfa/setup", token).get_json()["code"] == "step_up_required"
    api.step_up(token, investigator)
    r = api.post("/mfa/setup", token)
    body = r.get_json()["data"]
    assert r.status_code == 201 and body["provisioning_uri"].startswith("otpauth://totp/TRACORA:")
    assert len(body["secret"]) >= 32
    assert api.get("/mfa/status", token).get_json()["data"]["setup_pending"] is True


def test_confirm_with_wrong_code_fails_and_mfa_stays_off(api, investigator):
    token = api.token(investigator)
    api.step_up(token, investigator)
    secret = api.post("/mfa/setup", token).get_json()["data"]["secret"]
    bad = "000000" if totp_at(secret) != "000000" else "111111"
    assert api.post("/mfa/confirm", token, {"code": bad}).status_code == 401
    assert api.post("/mfa/confirm", token, {"code": "abc"}).status_code == 422
    assert api.get("/users/me", token).get_json()["data"]["mfa_enabled"] is False


def test_secret_is_encrypted_at_rest(api, app, investigator, enroll_mfa):
    secret, _ = enroll_mfa(investigator)
    with app.app_context():
        from app.models import MFACredential
        cred = MFACredential.query.filter_by(user_id=investigator.id).one()
        assert secret not in cred.secret_encrypted and cred.secret_encrypted.startswith("gAAAA")
        assert cred.key_id == app.extensions["tracora_mfa_encryptor"].primary_key_id
        assert cred.last_used_counter is not None


def test_otp_replay_is_rejected(api, investigator, enroll_mfa):
    secret, _ = enroll_mfa(investigator)
    code = totp_at(secret, 0)
    first = api.post("/auth/login", json={"email": investigator.email, "password": investigator.password}).get_json()["data"]
    assert api.post("/auth/login/mfa", json={"mfa_token": first["mfa_token"], "code": code}).status_code == 200
    second = api.post("/auth/login", json={"email": investigator.email, "password": investigator.password}).get_json()["data"]
    r = api.post("/auth/login/mfa", json={"mfa_token": second["mfa_token"], "code": code})
    assert r.status_code == 401 and r.get_json()["code"] == "invalid_mfa_code"
    # an older (lower-counter) valid code is also refused: counters only move forward
    r = api.post("/auth/login/mfa", json={"mfa_token": second["mfa_token"], "code": totp_at(secret, -1)})
    assert r.status_code == 401
    assert api.post("/auth/login/mfa", json={"mfa_token": second["mfa_token"], "code": totp_at(secret, 1)}).status_code == 200


def test_time_window_tolerance(api, investigator, enroll_mfa):
    secret, _ = enroll_mfa(investigator)
    login = api.post("/auth/login", json={"email": investigator.email, "password": investigator.password}).get_json()["data"]
    assert api.post("/auth/login/mfa", json={"mfa_token": login["mfa_token"], "code": totp_at(secret, 3)}).status_code == 401
    assert api.post("/auth/login/mfa", json={"mfa_token": login["mfa_token"], "code": totp_at(secret, 1)}).status_code == 200


def test_recovery_codes_single_use_and_regeneration(api, investigator, enroll_mfa):
    secret, codes = enroll_mfa(investigator)

    def login_with(code):
        ch = api.post("/auth/login", json={"email": investigator.email, "password": investigator.password}).get_json()["data"]
        return api.post("/auth/login/mfa", json={"mfa_token": ch["mfa_token"], "recovery_code": code})

    r = login_with(codes[0])
    assert r.status_code == 200 and r.get_json()["data"]["mfa_method"] == "recovery_code"
    assert login_with(codes[0]).status_code == 401  # single use
    assert login_with(codes[0].lower().replace("-", "")).status_code == 401
    token = r.get_json()["data"]["access_token"]
    assert api.get("/mfa/status", token).get_json()["data"]["recovery_codes_remaining"] == 9
    # regeneration requires step-up (password + current factor) and invalidates old codes
    assert api.post("/mfa/recovery-codes/regenerate", token).get_json()["code"] == "step_up_required"
    api.step_up(token, investigator, code=totp_at(secret, 0))
    new_codes = api.post("/mfa/recovery-codes/regenerate", token).get_json()["data"]["recovery_codes"]
    assert len(new_codes) == 10 and not set(new_codes) & set(codes)
    assert login_with(codes[1]).status_code == 401
    assert login_with(new_codes[0]).status_code == 200


def test_mfa_lockout_after_repeated_failures(api, app, investigator, enroll_mfa):
    secret, _ = enroll_mfa(investigator)
    ch = api.post("/auth/login", json={"email": investigator.email, "password": investigator.password}).get_json()["data"]
    wrong = "123456" if totp_at(secret, 0) != "123456" else "654321"
    for _ in range(app.config["MFA_MAX_FAILURES"]):
        assert api.post("/auth/login/mfa", json={"mfa_token": ch["mfa_token"], "code": wrong}).status_code == 401
    r = api.post("/auth/login/mfa", json={"mfa_token": ch["mfa_token"], "code": totp_at(secret, 0)})
    assert r.status_code == 429 and r.get_json()["code"] == "mfa_locked" and "Retry-After" in r.headers


def test_invalid_and_tampered_challenge_tokens(api, investigator, enroll_mfa):
    secret, _ = enroll_mfa(investigator)
    assert api.post("/auth/login/mfa", json={"mfa_token": "garbage", "code": totp_at(secret, 0)}).status_code == 401
    ch = api.post("/auth/login", json={"email": investigator.email, "password": investigator.password}).get_json()["data"]
    tampered = ch["mfa_token"][:-3] + "AAA"
    assert api.post("/auth/login/mfa", json={"mfa_token": tampered, "code": totp_at(secret, 0)}).status_code == 401
    # a challenge token is not an API access token
    assert api.get("/users/me", ch["mfa_token"]).status_code == 401
    both = api.post("/auth/login/mfa", json={"mfa_token": ch["mfa_token"], "code": totp_at(secret, 0), "recovery_code": "AAAA-BBBB"})
    assert both.status_code == 422


def test_disable_mfa(api, investigator, enroll_mfa):
    secret, _ = enroll_mfa(investigator)
    login = api.post("/auth/login", json={"email": investigator.email, "password": investigator.password}).get_json()["data"]
    tokens = api.post("/auth/login/mfa", json={"mfa_token": login["mfa_token"], "code": totp_at(secret, 0)}).get_json()["data"]
    token = tokens["access_token"]
    assert api.post("/mfa/disable", token).status_code == 403
    assert api.post("/auth/step-up", token, {"password": investigator.password}).status_code == 422  # needs a code
    api.step_up(token, investigator, code=totp_at(secret, 1))
    assert api.post("/mfa/disable", token).status_code == 200
    r = api.post("/auth/login", json={"email": investigator.email, "password": investigator.password})
    assert "access_token" in r.get_json()["data"]


def test_cannot_enrol_twice(api, investigator, enroll_mfa):
    secret, _ = enroll_mfa(investigator)
    login = api.login(investigator)  # MFA challenge required now
    assert login["mfa_required"] is True
    tokens = api.post("/auth/login/mfa", json={"mfa_token": login["mfa_token"], "code": totp_at(secret, 0)}).get_json()["data"]
    api.step_up(tokens["access_token"], investigator, code=totp_at(secret, 1))
    r = api.post("/mfa/setup", tokens["access_token"])
    assert r.status_code == 409 and r.get_json()["code"] == "mfa_already_enabled"


def test_encryption_key_rotation(api, app, investigator, enroll_mfa):
    from app.extensions import db
    from app.models import MFACredential
    from app.services import mfa_service
    from app.utils.mfa_encryption import MFAEncryptor
    secret, _ = enroll_mfa(investigator)
    old_encryptor = app.extensions["tracora_mfa_encryptor"]
    new_encryptor = MFAEncryptor(f"rot2:{MFAEncryptor.generate_key()},{app.config['MFA_ENCRYPTION_KEYS']}")
    app.extensions["tracora_mfa_encryptor"] = new_encryptor
    try:
        with app.app_context():
            assert mfa_service.rotate_encryption_keys() >= 1
            cred = MFACredential.query.filter_by(user_id=investigator.id).one()
            assert cred.key_id == "rot2"
            assert new_encryptor.decrypt(cred.key_id, cred.secret_encrypted) == secret
            with pytest.raises(Exception):
                old_encryptor.decrypt(cred.key_id, cred.secret_encrypted)
            db.session.rollback()
        login = api.post("/auth/login", json={"email": investigator.email, "password": investigator.password}).get_json()["data"]
        assert api.post("/auth/login/mfa", json={"mfa_token": login["mfa_token"], "code": totp_at(secret, 1)}).status_code == 200
    finally:
        app.extensions["tracora_mfa_encryptor"] = old_encryptor


def test_encryptor_unit_rejects_unknown_key_and_tampering():
    from app.utils.mfa_encryption import MFAEncryptionError, MFAEncryptor
    enc = MFAEncryptor(f"a:{MFAEncryptor.generate_key()}")
    kid, token = enc.encrypt("JBSWY3DPEHPK3PXP")
    assert enc.decrypt(kid, token) == "JBSWY3DPEHPK3PXP"
    with pytest.raises(MFAEncryptionError):
        enc.decrypt("zzz", token)
    with pytest.raises(MFAEncryptionError):
        enc.decrypt(kid, token[:-4] + "AAAA")


@pytest.mark.concurrency
def test_concurrent_otp_verification_accepts_exactly_one(api, app, investigator, enroll_mfa):
    secret, _ = enroll_mfa(investigator)
    code = totp_at(secret, 0)
    challenges = [api.post("/auth/login", json={"email": investigator.email, "password": investigator.password}).get_json()["data"]["mfa_token"]
                  for _ in range(6)]

    def attempt(token):
        return lambda client: client.post("/api/v1/auth/login/mfa", json={"mfa_token": token, "code": code}).status_code

    results = run_concurrently(app, [attempt(t) for t in challenges])
    assert sorted(results).count(200) == 1, results
    assert all(r in (200, 401) for r in results)


@pytest.mark.concurrency
def test_concurrent_recovery_code_use_accepts_exactly_one(api, app, investigator, enroll_mfa):
    _, codes = enroll_mfa(investigator)
    challenges = [api.post("/auth/login", json={"email": investigator.email, "password": investigator.password}).get_json()["data"]["mfa_token"]
                  for _ in range(6)]

    def attempt(token):
        return lambda client: client.post("/api/v1/auth/login/mfa", json={"mfa_token": token, "recovery_code": codes[0]}).status_code

    results = run_concurrently(app, [attempt(t) for t in challenges])
    assert results.count(200) == 1, results


def test_concurrent_logins_do_not_break_replay_state(api, app, investigator, enroll_mfa):
    """Sequential distinct codes keep working after concurrent attempts (no counter corruption)."""
    secret, _ = enroll_mfa(investigator)
    ch = api.post("/auth/login", json={"email": investigator.email, "password": investigator.password}).get_json()["data"]
    results = run_concurrently(app, [
        lambda c: c.post("/api/v1/auth/login/mfa", json={"mfa_token": ch["mfa_token"], "code": totp_at(secret, 0)}).status_code
        for _ in range(3)])
    assert results.count(200) == 1
    ch2 = api.post("/auth/login", json={"email": investigator.email, "password": investigator.password}).get_json()["data"]
    assert api.post("/auth/login/mfa", json={"mfa_token": ch2["mfa_token"], "code": totp_at(secret, 1)}).status_code == 200
