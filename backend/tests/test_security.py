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


def test_clamav_scanner_accepts_clean_response_and_sends_stream(monkeypatch):
    from app.core.malware import scan_bytes

    class FakeSocket:
        def __init__(self):
            self.sent = bytearray()
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def settimeout(self, value):
            self.timeout = value
        def sendall(self, value):
            self.sent.extend(value)
        def recv(self, size):
            return b"stream: OK\0"

    fake = FakeSocket()
    monkeypatch.setattr("app.core.malware.socket.create_connection", lambda *a, **k: fake)
    assert scan_bytes(b"harmless", "clamav", 3310) == "clean"
    assert fake.sent.startswith(b"zINSTREAM\0")
    assert fake.sent.endswith(b"\0\0\0\0")


def test_clamav_scanner_rejects_infected_content(monkeypatch):
    import pytest
    from app.core.malware import MalwareDetected, scan_bytes

    class FakeSocket:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def settimeout(self, value):
            pass
        def sendall(self, value):
            pass
        def recv(self, size):
            return b"stream: Eicar-Test-Signature FOUND\0"

    monkeypatch.setattr("app.core.malware.socket.create_connection", lambda *a, **k: FakeSocket())
    with pytest.raises(MalwareDetected):
        scan_bytes(b"test", "clamav", 3310)


def test_clamav_scanner_fails_closed_when_unavailable(monkeypatch):
    import pytest
    from app.core.malware import ScannerUnavailable, scan_bytes

    def unavailable(*args, **kwargs):
        raise OSError("connection refused")

    monkeypatch.setattr("app.core.malware.socket.create_connection", unavailable)
    with pytest.raises(ScannerUnavailable):
        scan_bytes(b"document", "clamav", 3310)


def test_clamav_disabled_mode_is_explicit_not_clean():
    from app.core.malware import scan_upload
    assert scan_upload(b"document", False, "clamav", 3310) == "disabled"


def test_bilingual_ocr_is_used_for_scanned_pdf(monkeypatch):
    from app.ai import rag
    from pypdf import PdfWriter
    import io
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=300)
    payload = io.BytesIO()
    writer.write(payload)
    monkeypatch.setattr(rag, "_ocr_pdf_pages", lambda raw, indexes: {0: "বাংলা ব্যাংক স্টেটমেন্ট English bank statement"})
    result = rag.extract_text("scan.pdf", "application/pdf", payload.getvalue())
    assert "বাংলা" in result and "English" in result


def test_image_ocr_validates_format_and_returns_text(monkeypatch):
    from app.ai import rag
    from PIL import Image
    import io
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), "white").save(buffer, format="PNG")
    monkeypatch.setattr(rag, "_ocr_image", lambda image: "বাংলা পরিচয় English identity")
    result = rag.extract_text("scan.png", "image/png", buffer.getvalue())
    assert "বাংলা" in result and "English" in result


def test_ocr_page_limit_rejects_large_scanned_pdf(monkeypatch):
    from app.ai import rag
    from pypdf import PdfWriter
    from fastapi import HTTPException
    import io
    import pytest
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=300)
    buffer = io.BytesIO()
    writer.write(buffer)
    monkeypatch.setattr(rag, "MAX_OCR_PAGES", 0)
    with pytest.raises(HTTPException) as exc:
        rag.extract_text("scan.pdf", "application/pdf", buffer.getvalue())
    assert exc.value.status_code == 422


def test_quarantine_encrypts_evidence_and_authenticates_tenant(tmp_path):
    import base64
    import pytest
    from app.core.quarantine import QuarantineUnavailable, store_evidence, _read_evidence

    key = base64.b64encode(b"q" * 32).decode()
    raw = b"malware-positive financial document bytes"
    evidence_id, digest = store_evidence(raw, "tenant-a", str(tmp_path), key)
    stored = (tmp_path / f"{evidence_id}.sqa").read_bytes()
    assert raw not in stored
    assert digest == __import__("hashlib").sha256(raw).hexdigest()
    assert (tmp_path / f"{evidence_id}.sqa").stat().st_mode & 0o777 == 0o600
    assert _read_evidence(evidence_id, "tenant-a", str(tmp_path), key) == raw
    with pytest.raises(QuarantineUnavailable):
        _read_evidence(evidence_id, "tenant-b", str(tmp_path), key)


def test_quarantine_rejects_invalid_key_and_tampered_ciphertext(tmp_path):
    import base64
    import pytest
    from app.core.quarantine import QuarantineUnavailable, store_evidence, _read_evidence

    with pytest.raises(QuarantineUnavailable):
        store_evidence(b"evidence", "tenant-a", str(tmp_path), "not-base64")
    key = base64.b64encode(b"k" * 32).decode()
    evidence_id, _ = store_evidence(b"evidence", "tenant-a", str(tmp_path), key)
    path = tmp_path / f"{evidence_id}.sqa"
    payload = bytearray(path.read_bytes())
    payload[-1] ^= 1
    path.write_bytes(payload)
    with pytest.raises(QuarantineUnavailable):
        _read_evidence(evidence_id, "tenant-a", str(tmp_path), key)


def test_quarantine_rejects_path_like_evidence_ids(tmp_path):
    import pytest
    from app.core.quarantine import QuarantineUnavailable, _read_evidence

    with pytest.raises(QuarantineUnavailable):
        _read_evidence("../outside", "tenant-a", str(tmp_path), "invalid")


def test_quarantine_retention_fails_closed_when_volume_is_missing(tmp_path):
    import pytest
    from app.core.quarantine_retention import purge_expired_once

    with pytest.raises(RuntimeError, match="volume is not mounted"):
        purge_expired_once(str(tmp_path / "missing-volume"))


def test_mfa_versioned_keyring_encrypt_decrypt_and_legacy_compatibility(monkeypatch):
    import base64
    import json
    from types import SimpleNamespace
    import pytest
    from app.core import security
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    old_key = b"o" * 32
    new_key = b"n" * 32
    old_encoded = base64.b64encode(old_key).decode()
    new_encoded = base64.b64encode(new_key).decode()
    monkeypatch.setattr(security, "settings", SimpleNamespace(
        mfa_encryption_key=old_encoded,
        mfa_encryption_keys="",
        mfa_encryption_active_key_id="",
    ))
    legacy = base64.b64encode(
        b"z" * 12 + AESGCM(old_key).encrypt(
            b"z" * 12, b"JBSWY3DPEHPK3PXP", b"sovereign-ai:mfa:v1"
        )
    ).decode()
    assert security.decrypt_mfa_secret(legacy) == "JBSWY3DPEHPK3PXP"

    security.settings.mfa_encryption_keys = json.dumps({
        "old-2026": old_encoded, "active-2027": new_encoded,
    })
    security.settings.mfa_encryption_active_key_id = "active-2027"
    encrypted = security.encrypt_mfa_secret("JBSWY3DPEHPK3PXP")
    assert encrypted.startswith("SMA2.active-2027.")
    assert security.decrypt_mfa_secret(encrypted) == "JBSWY3DPEHPK3PXP"

    # Retain the old key ID to decrypt data written before a key switch.
    security.settings.mfa_encryption_active_key_id = "old-2026"
    old_version = security.encrypt_mfa_secret("JBSWY3DPEHPK3PXP")
    security.settings.mfa_encryption_active_key_id = "active-2027"
    assert security.decrypt_mfa_secret(old_version) == "JBSWY3DPEHPK3PXP"

    security.settings.mfa_encryption_keys = json.dumps({"old-2026": old_encoded})
    with pytest.raises(Exception):
        security.decrypt_mfa_secret(encrypted)


def test_mfa_keyring_rejects_invalid_active_key(monkeypatch):
    import base64
    import json
    from types import SimpleNamespace
    import pytest
    from fastapi import HTTPException
    from app.core import security

    monkeypatch.setattr(security, "settings", SimpleNamespace(
        mfa_encryption_key="",
        mfa_encryption_keys=json.dumps({"key-a": base64.b64encode(b"a" * 32).decode()}),
        mfa_encryption_active_key_id="missing",
    ))
    with pytest.raises(HTTPException) as exc:
        security.encrypt_mfa_secret("secret")
    assert exc.value.status_code == 503


def test_production_bootstrap_rejects_demo_tenant_and_identity():
    import os
    import subprocess
    import sys
    from pathlib import Path

    backend_dir = Path(__file__).resolve().parents[1]
    base = os.environ.copy()
    base.update({
        "ENVIRONMENT": "production",
        "JWT_SECRET": "p" * 48,
        "BOOTSTRAP_TENANT_ID": "demo-bank",
        "BOOTSTRAP_TENANT_NAME": "Demo Financial Institution",
        "BOOTSTRAP_ADMIN_EMAIL": "admin@example.local",
        "BOOTSTRAP_ADMIN_PASSWORD": "production-only-unique-password-123",
    })

    cases = [
        ("BOOTSTRAP_TENANT_ID", "demo-bank", "BOOTSTRAP_TENANT_ID"),
        ("BOOTSTRAP_TENANT_NAME", "Demo Financial Institution", "BOOTSTRAP_TENANT_NAME"),
        ("BOOTSTRAP_ADMIN_EMAIL", "admin@example.local", "BOOTSTRAP_ADMIN_EMAIL"),
    ]
    for variable, value, expected in cases:
        env = base.copy()
        env.update({
            "BOOTSTRAP_TENANT_ID": "institution-01",
            "BOOTSTRAP_TENANT_NAME": "Example Bank",
            "BOOTSTRAP_ADMIN_EMAIL": "bootstrap@example.com",
        })
        env[variable] = value
        result = subprocess.run(
            [sys.executable, "-c", "import app.core.config"],
            cwd=backend_dir, env=env, capture_output=True, text=True, check=False,
        )
        assert result.returncode != 0
        assert expected in result.stderr



def test_mfa_rotation_report_counts_legacy_and_old_v2_key_ids(monkeypatch):
    from contextlib import contextmanager
    from app.scripts import rotate_mfa_keys as rotation

    class Result:
        def __init__(self, rows=None, values=None):
            self.rows = rows or []
            self.values = values or []
        def scalars(self):
            return self
        def all(self):
            return self.values if self.values else self.rows
        def mappings(self):
            return self

    class FakeDB:
        def __init__(self):
            self.updates = []
        def execute(self, statement, params=None):
            sql = str(statement)
            if "SELECT id FROM tenants" in sql:
                return Result(values=["tenant-a"])
            if "SELECT id,mfa_secret,mfa_pending_secret" in sql:
                return Result(rows=[{
                    "id": "user-1",
                    "mfa_secret": "SMA2.old-key.ciphertext",
                    "mfa_pending_secret": "legacy-v1-ciphertext",
                }, {
                    "id": "user-2",
                    "mfa_secret": "SMA2.active-key.ciphertext",
                    "mfa_pending_secret": None,
                }])
            if "UPDATE users" in sql:
                self.updates.append(params)
            return Result()

    db = FakeDB()

    @contextmanager
    def fake_db_session(tenant=None):
        yield db

    monkeypatch.setattr(rotation, "db_session", fake_db_session)
    monkeypatch.setattr(rotation, "_mfa_keyring", lambda: (
        {"old-key": b"o" * 32, "active-key": b"a" * 32}, "active-key"
    ))
    monkeypatch.setattr(rotation, "decrypt_mfa_secret", lambda value: "decrypted")
    monkeypatch.setattr(rotation, "encrypt_mfa_secret", lambda value: "SMA2.active-key.reencrypted")
    audit_calls = []
    monkeypatch.setattr(rotation, "audit_event", lambda *args, **kwargs: audit_calls.append((args, kwargs)))

    dry_run = rotation.rotate(apply=False)
    assert dry_run["legacy_v1_remaining_before_rotation"] == 1
    assert dry_run["non_active_v2_remaining_before_rotation"] == 1
    assert dry_run["old_key_ids_remaining_before_rotation"] == {"old-key": 1}
    assert dry_run["already_active"] == 1
    assert dry_run["secrets_rotated"] == 0
    assert dry_run["database_changed"] is False
    assert not db.updates
    assert not audit_calls

    applied = rotation.rotate(apply=True)
    assert applied["secrets_rotated"] == 2
    assert applied["database_changed"] is True
    assert len(db.updates) == 1
    assert len(audit_calls) == 1
    assert applied["old_keys_removed"] is False


def test_platform_admin_does_not_bypass_endpoint_role_allow_list():
    import asyncio
    import pytest
    from fastapi import HTTPException
    from app.core.security import require_roles

    admin = {"role": "platform_admin", "permissions": set(), "tenant": "tenant-a"}
    dependency = require_roles("risk_analyst")
    with pytest.raises(HTTPException) as exc:
        asyncio.run(dependency(user=admin))
    assert exc.value.status_code == 403


def test_platform_admin_role_can_be_allowed_explicitly():
    import asyncio
    from app.core.security import require_roles

    admin = {"role": "platform_admin", "permissions": set(), "tenant": "tenant-a"}
    dependency = require_roles("platform_admin", "risk_analyst")
    assert asyncio.run(dependency(user=admin)) is admin


def test_platform_admin_must_have_explicit_endpoint_permissions():
    import asyncio
    import pytest
    from fastapi import HTTPException
    from app.core.security import require_permissions

    admin = {"role": "platform_admin", "permissions": set(), "tenant": "tenant-a"}
    dependency = require_permissions("banking.read", "documents.read")
    with pytest.raises(HTTPException) as exc:
        asyncio.run(dependency(user=admin))
    assert exc.value.status_code == 403


def test_platform_admin_with_explicit_endpoint_permissions_is_allowed():
    import asyncio
    from app.core.security import require_permissions

    admin = {
        "role": "platform_admin",
        "permissions": {"banking.read", "documents.read"},
        "tenant": "tenant-a",
    }
    dependency = require_permissions("banking.read", "documents.read")
    assert asyncio.run(dependency(user=admin)) is admin


def test_non_admin_still_requires_explicit_module_permissions():
    import asyncio
    import pytest
    from fastapi import HTTPException
    from app.core.security import require_permissions

    analyst = {"role": "risk_analyst", "permissions": {"risk.read"}, "tenant": "tenant-a"}
    dependency = require_permissions("banking.read")
    with pytest.raises(HTTPException) as exc:
        asyncio.run(dependency(user=analyst))
    assert exc.value.status_code == 403
