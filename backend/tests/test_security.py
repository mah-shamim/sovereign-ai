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
