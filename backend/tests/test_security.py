from app.core.security import hash_password, verify_password, issue_token, decode_token

def test_password_hash_roundtrip():
    encoded=hash_password("Strong-password-123!")
    assert verify_password("Strong-password-123!",encoded)
    assert not verify_password("wrong-password",encoded)

def test_signed_token_roundtrip():
    token=issue_token("u1","risk_analyst","tenant1")
    assert decode_token(token)["tenant"] == "tenant1"
