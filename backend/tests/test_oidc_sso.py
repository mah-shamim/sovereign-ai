import base64
from types import SimpleNamespace
import pytest

def test_oidc_encryption_is_tenant_and_purpose_bound(monkeypatch):
    from app.routers import sso
    monkeypatch.setattr(sso,"settings",SimpleNamespace(oidc_encryption_key=base64.b64encode(b"k"*32).decode()))
    value=sso._crypt("secret","tenant-a","client-secret")
    assert sso._crypt(value,"tenant-a","client-secret",True)=="secret"
    with pytest.raises(Exception): sso._crypt(value,"tenant-b","client-secret",True)
    with pytest.raises(Exception): sso._crypt(value,"tenant-a","pkce:other",True)

def test_oidc_encryption_rejects_bad_key(monkeypatch):
    from app.routers import sso
    monkeypatch.setattr(sso,"settings",SimpleNamespace(oidc_encryption_key="bad"))
    with pytest.raises(Exception): sso._crypt("secret","tenant","purpose")

def test_oidc_endpoint_rejects_http_and_private_hosts():
    from app.routers import sso
    with pytest.raises(Exception): sso._safe_url("http://idp.example.test")
    with pytest.raises(Exception): sso._safe_url("https://localhost/metadata")
    with pytest.raises(Exception): sso._safe_url("https://127.0.0.1/metadata")

def test_oidc_discovery_rejects_cross_origin_and_issuer_mismatch(monkeypatch):
    from app.routers import sso
    monkeypatch.setattr(sso,"_safe_url",lambda value: None)
    monkeypatch.setattr(sso,"_get_json",lambda value:{
      "issuer":"https://idp.example.test","authorization_endpoint":"https://idp.example.test/auth",
      "token_endpoint":"https://attacker.example.test/token","jwks_uri":"https://idp.example.test/jwks",
      "response_types_supported":["code"]})
    with pytest.raises(Exception): sso._discovery("https://idp.example.test")

def test_oidc_discovery_requires_exact_issuer(monkeypatch):
    from app.routers import sso
    monkeypatch.setattr(sso,"_safe_url",lambda value: None)
    monkeypatch.setattr(sso,"_get_json",lambda value:{
      "issuer":"https://wrong.example.test","authorization_endpoint":"https://idp.example.test/auth",
      "token_endpoint":"https://idp.example.test/token","jwks_uri":"https://idp.example.test/jwks",
      "response_types_supported":["code"]})
    with pytest.raises(Exception): sso._discovery("https://idp.example.test")
