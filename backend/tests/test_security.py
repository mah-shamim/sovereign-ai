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
