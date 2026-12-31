import uuid

import pytest
from sqlalchemy import text


@pytest.fixture()
def scene(api, investigator):
    token = api.token(investigator)
    case = api.create_case(token)
    ev = api.evidence(token, case["id"])
    api.post(f"/evidence/{ev['id']}/verify", token)
    api.get(f"/evidence/{ev['id']}/download-url", token)
    return token, case, ev


def test_history_is_sequential_and_chain_verifies(api, scene):
    token, case, ev = scene
    items = api.get(f"/evidence/{ev['id']}/custody", token).get_json()["data"]["items"]
    assert [i["sequence"] for i in items] == [1, 2, 3]
    assert [i["action"] for i in items] == ["acquired", "integrity_verified", "access_granted"]
    assert items[0]["prev_hash"] == "0" * 64 and items[1]["prev_hash"] == items[0]["entry_hash"]
    assert all(i["actor"]["id"] for i in items) and all(i["timestamp"] for i in items)
    verification = api.get(f"/evidence/{ev['id']}/custody/verify", token).get_json()["data"]
    assert verification["valid"] and verification["entries_checked"] == 3 and verification["head_hash"] == items[-1]["entry_hash"]


def test_custody_state_snapshots(api, scene):
    token, case, ev = scene
    items = api.get(f"/evidence/{ev['id']}/custody", token).get_json()["data"]["items"]
    verified = items[1]
    assert verified["previous_state"]["status"] == "acquired" and verified["new_state"]["status"] == "verified"
    assert verified["verification"]["ok"] is True and verified["hash_info"]["sha256"] == ev["sha256"]


def test_no_write_api_for_custody(api, scene):
    token, case, ev = scene
    assert api.post(f"/evidence/{ev['id']}/custody", token, {"action": "acquired"}).status_code == 405
    assert api.patch(f"/evidence/{ev['id']}/custody", token, {"action": "x"}).status_code == 405
    assert api.delete(f"/evidence/{ev['id']}/custody", token).status_code == 405
    assert api.delete(f"/evidence/{ev['id']}/custody/1", token).status_code == 404


def test_database_blocks_mutation_of_history(api, app, scene):
    token, case, ev = scene
    from app.extensions import db
    for stmt in ("UPDATE chain_of_custody SET action = 'acquired' WHERE evidence_id = :e",
                 "DELETE FROM chain_of_custody WHERE evidence_id = :e",
                 "TRUNCATE chain_of_custody"):
        with app.app_context():
            with pytest.raises(Exception, match="append-only"):
                db.session.execute(text(stmt), {"e": ev["id"]} if ":e" in stmt else {})
                db.session.commit()
            db.session.rollback()


def test_tampering_by_privileged_user_is_detected(api, app, scene):
    """Even if someone with owner rights disables the trigger, the hash chain exposes the change."""
    token, case, ev = scene
    from app.extensions import db
    original = None
    with app.app_context():
        original = db.session.execute(text("SELECT hash_info::text FROM chain_of_custody WHERE evidence_id=:e AND sequence=1"),
                                      {"e": ev["id"]}).scalar()
        try:
            db.session.execute(text("ALTER TABLE chain_of_custody DISABLE TRIGGER trg_chain_of_custody_immutable"))
            db.session.execute(text("UPDATE chain_of_custody SET hash_info = '{\"sha256\": \"forged\"}'::jsonb "
                                    "WHERE evidence_id=:e AND sequence=1"), {"e": ev["id"]})
            db.session.commit()
        finally:
            pass
    try:
        result = api.get(f"/evidence/{ev['id']}/custody/verify", token).get_json()["data"]
        assert result["valid"] is False
        assert {"sequence": 1, "error": "entry_hash_mismatch"} in result["errors"]
    finally:
        with app.app_context():
            db.session.execute(text("UPDATE chain_of_custody SET hash_info = CAST(:h AS jsonb) WHERE evidence_id=:e AND sequence=1"),
                               {"h": original, "e": ev["id"]})
            db.session.execute(text("ALTER TABLE chain_of_custody ENABLE TRIGGER trg_chain_of_custody_immutable"))
            db.session.commit()
    assert api.get(f"/evidence/{ev['id']}/custody/verify", token).get_json()["data"]["valid"] is True


def test_deleted_entry_is_detected_as_sequence_gap(api, app, scene):
    token, case, ev = scene
    from app.extensions import db
    with app.app_context():
        rows = db.session.execute(text("SELECT * FROM chain_of_custody WHERE evidence_id=:e AND sequence=2"), {"e": ev["id"]}).mappings().one()
        saved = dict(rows)
        db.session.execute(text("ALTER TABLE chain_of_custody DISABLE TRIGGER trg_chain_of_custody_immutable"))
        db.session.execute(text("DELETE FROM chain_of_custody WHERE id=:i"), {"i": saved["id"]})
        db.session.commit()
    try:
        errors = api.get(f"/evidence/{ev['id']}/custody/verify", token).get_json()["data"]["errors"]
        assert any(e["error"] == "sequence_gap" for e in errors) and any(e["error"] == "broken_link" for e in errors)
    finally:
        with app.app_context():
            db.session.execute(text(
                "INSERT INTO chain_of_custody (id, evidence_id, case_id, sequence, actor_id, action, previous_state, new_state,"
                " hash_info, transfer_id, verification, created_at, prev_hash, entry_hash) VALUES (:id, :evidence_id, :case_id,"
                " :sequence, :actor_id, :action, CAST(:ps AS jsonb), CAST(:ns AS jsonb), CAST(:hi AS jsonb), :transfer_id,"
                " CAST(:v AS jsonb), :created_at, :prev_hash, :entry_hash)"),
                {**{k: saved[k] for k in ("id", "evidence_id", "case_id", "sequence", "actor_id", "action", "transfer_id",
                                          "created_at", "prev_hash", "entry_hash")},
                 "ps": __import__("json").dumps(saved["previous_state"]), "ns": __import__("json").dumps(saved["new_state"]),
                 "hi": __import__("json").dumps(saved["hash_info"]), "v": __import__("json").dumps(saved["verification"])})
            db.session.execute(text("ALTER TABLE chain_of_custody ENABLE TRIGGER trg_chain_of_custody_immutable"))
            db.session.commit()
    assert api.get(f"/evidence/{ev['id']}/custody/verify", token).get_json()["data"]["valid"] is True


def test_custody_read_authorisation(api, scene, make_user, auditor):
    token, case, ev = scene
    observer = make_user()
    api.add_member(token, case["id"], observer, "observer")
    assert api.get(f"/evidence/{ev['id']}/custody", api.token(observer)).status_code == 200
    assert api.get(f"/evidence/{ev['id']}/custody", api.token(auditor)).status_code == 200
    stranger = api.token(make_user())
    assert api.get(f"/evidence/{ev['id']}/custody", stranger).status_code == 404
    assert api.get(f"/evidence/{ev['id']}/custody/verify", stranger).status_code == 404
    assert api.get(f"/cases/{case['id']}/custody", stranger).status_code == 404


def test_case_wide_custody_listing(api, scene):
    token, case, ev = scene
    other = api.evidence(token, case["id"])
    items = api.get(f"/cases/{case['id']}/custody?per_page=100", token).get_json()["data"]["items"]
    assert {i["evidence_id"] for i in items} == {ev["id"], other["id"]}
    assert all(uuid.UUID(i["case_id"]) == uuid.UUID(case["id"]) for i in items)
