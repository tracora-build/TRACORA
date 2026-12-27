from app.services.audit_service import AuditService


def test_audit_hash_is_generated():
    data = {
        "action": "TEST",
        "result": "SUCCESS"
    }

    result = AuditService._calculate_log_hash(data)

    assert isinstance(result, str)
    assert len(result) == 64


def test_audit_hash_is_consistent():
    data = {
        "action": "TEST",
        "result": "SUCCESS"
    }

    hash_one = AuditService._calculate_log_hash(data)
    hash_two = AuditService._calculate_log_hash(data)

    assert hash_one == hash_two


def test_canonical_json_is_consistent():
    data = {
        "action": "TEST",
        "result": "SUCCESS"
    }

    result_one = AuditService._canonical_json(data)
    result_two = AuditService._canonical_json(data)

    assert result_one == result_two