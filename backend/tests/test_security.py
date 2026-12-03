from app.core.security import hash_password, verify_password, issue_token, decode_token, new_refresh_token, refresh_tenant, token_hash

def test_password_hash_roundtrip():
    encoded = hash_password("Strong-password-123!")
    assert verify_password("Strong-password-123!", encoded)
    assert not verify_password("wrong-password", encoded)

def test_signed_token_roundtrip():
    token = issue_token("u1", "risk_analyst", "tenant1", "session1")
    claims = decode_token(token)
    assert claims["tenant"] == "tenant1"
    assert claims["sid"] == "session1"

def test_refresh_token_contains_tenant_and_is_hashed():
    token = new_refresh_token("tenant-01")
    assert refresh_tenant(token) == "tenant-01"
    assert token_hash(token) != token


def test_audit_chain_verifier_detects_tampering_and_reports_legacy_prefix():
    from datetime import datetime, timezone
    from app.core.audit_verify import event_digest, verify_audit_rows

    first = {
        "id": 10, "tenant_id": "tenant-a", "actor": "user-a", "action": "login",
        "details": {"ip": "127.0.0.1", "mfa": True}, "previous_hash": None,
        "event_hash": None, "request_id": None,
        "created_at": datetime(2026, 12, 3, 6, 0, tzinfo=timezone.utc),
    }
    second = {
        "id": 14, "tenant_id": "tenant-a", "actor": "user-a", "action": "logout",
        "details": {"reason": "user"}, "previous_hash": None,
        "event_hash": None, "request_id": "req-1",
        "created_at": datetime(2026, 12, 3, 6, 5, tzinfo=timezone.utc),
    }
    second["event_hash"] = event_digest(second)
    third = {
        "id": 19, "tenant_id": "tenant-a", "actor": "user-b", "action": "role.changed",
        "details": {"role": "analyst"}, "previous_hash": second["event_hash"],
        "event_hash": None, "request_id": "req-2",
        "created_at": datetime(2026, 12, 3, 6, 10, tzinfo=timezone.utc),
    }
    third["event_hash"] = event_digest(third)

    result = verify_audit_rows([first, second, third])
    assert result["valid"] is True
    assert result["legacy_unhashed_events"] == 1
    assert result["events_checked"] == 2

    tampered = dict(third, details={"role": "platform_admin"})
    result = verify_audit_rows([first, second, tampered])
    assert result["valid"] is False
    assert result["failure"]["reason"] == "event_hash_mismatch"
    legacy_only = verify_audit_rows([first])
    assert legacy_only["valid"] is None
    assert legacy_only["status"] == "legacy_only"
