import base64
from types import SimpleNamespace
import pytest


def test_saml_metadata_rejects_doctype_and_entities():
    from app.routers import saml_sso
    with pytest.raises(Exception):
        saml_sso._parse_metadata('<!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]><x>&e;</x>')


def test_saml_metadata_requires_https_and_certificate(monkeypatch):
    from app.routers import saml_sso
    monkeypatch.setattr(saml_sso.OneLogin_Saml2_IdPMetadataParser, "parse", lambda xml: {
        "idp": {"entityId": "https://idp.example.test",
                "singleSignOnService": {"url": "http://idp.example.test/sso"},
                "x509cert": "cert"}})
    with pytest.raises(Exception):
        saml_sso._parse_metadata("<EntityDescriptor/>")


def test_saml_metadata_accepts_https_endpoint(monkeypatch):
    from app.routers import saml_sso
    monkeypatch.setattr(saml_sso.OneLogin_Saml2_IdPMetadataParser, "parse", lambda xml: {
        "idp": {"entityId": "https://idp.example.test",
                "singleSignOnService": {"url": "https://idp.example.test/sso"},
                "x509cert": "cert"}})
    assert saml_sso._parse_metadata("<EntityDescriptor/>")["idp"]["x509cert"] == "cert"


def test_saml_metadata_encryption_is_tenant_bound(monkeypatch):
    from app.routers import saml_sso
    monkeypatch.setattr(saml_sso, "settings", SimpleNamespace(
        saml_encryption_key=base64.b64encode(b"k" * 32).decode()))
    ciphertext = saml_sso._encrypt("<metadata/>", "tenant-a")
    assert saml_sso._encrypt(ciphertext, "tenant-a", True) == "<metadata/>"
    with pytest.raises(Exception):
        saml_sso._encrypt(ciphertext, "tenant-b", True)


def test_saml_response_limit_is_bounded():
    from app.routers.saml_sso import MAX_SAML_RESPONSE_CHARS
    assert MAX_SAML_RESPONSE_CHARS == 2_000_000
