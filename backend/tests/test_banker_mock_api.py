import os
import time
os.environ.setdefault("BANKER_MOCK_BANK_ID", "bank-06")
os.environ.setdefault("BANKER_MOCK_HMAC_KEY", "test-module-import-key-" + "z" * 32)
from fastapi.testclient import TestClient
from app.mock_banker_api import create_app
from app.services.banker_mock_client import signed_headers

KEY = "synthetic-demo-key-bank-06-" + "x" * 24


def test_mock_banker_api_requires_valid_hmac_and_is_read_only():
    client = TestClient(create_app("bank-06", KEY))
    assert client.get("/health").status_code == 200
    path = "/api/v1/accounts"
    headers = signed_headers(KEY, "GET", path, {"limit": 2, "cursor": "0"}, int(time.time()))
    response = client.get(path, params={"limit": 2, "cursor": "0"}, headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert len(body["items"]) == 2
    assert body["data_classification"] == "SYNTHETIC_DEMO_ONLY"
    assert body["bank_id"] == "bank-06"
    assert client.post(path, headers=signed_headers(KEY, "POST", path)).status_code == 405


def test_mock_banker_api_rejects_bad_signature_and_cross_bank_account():
    client = TestClient(create_app("bank-06", KEY))
    response = client.get("/api/v1/bank/profile", headers={"X-Demo-Timestamp": str(int(time.time())),
                                                           "X-Demo-Signature": "0" * 64})
    assert response.status_code == 401
    path = "/api/v1/statements/bank-07-SYN-ACC-0001"
    headers = signed_headers(KEY, "GET", path)
    assert client.get(path, headers=headers).status_code == 404


def test_signer_rejects_short_key():
    import pytest
    with pytest.raises(ValueError):
        signed_headers("short", "GET", "/api/v1/accounts")
