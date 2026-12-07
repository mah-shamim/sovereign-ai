import base64
import json

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat

from app.core.audit_export_signature import sign_audit_export
from app.scripts.verify_audit_export import main, verify_files


def _signed_export():
    private = Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    private_raw = private.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())
    payload = {"tenant_id": "demo-bank-a", "chain_anchor": None, "events": []}
    signed = sign_audit_export(payload, base64.b64encode(private_raw).decode(), "audit-key-2026")
    return signed, base64.b64encode(public).decode()


def test_cli_accepts_valid_chain_and_signature_from_external_keyring(tmp_path, capsys):
    payload, public = _signed_export()
    export_file, keyring_file = tmp_path / "export.json", tmp_path / "trusted-keys.json"
    export_file.write_text(json.dumps(payload), encoding="utf-8")
    keyring_file.write_text(json.dumps({"audit-key-2026": public}), encoding="utf-8")
    assert main([str(export_file), "--trusted-keyring", str(keyring_file)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["accepted"] is True
    assert report["chain"]["tenant_id"] == "demo-bank-a"
    assert report["signature"]["status"] == "verified"


def test_cli_rejects_untrusted_key_id(tmp_path):
    payload, public = _signed_export()
    export_file, keyring_file = tmp_path / "export.json", tmp_path / "trusted-keys.json"
    export_file.write_text(json.dumps(payload), encoding="utf-8")
    keyring_file.write_text(json.dumps({"different-key": public}), encoding="utf-8")
    report = verify_files(str(export_file), str(keyring_file))
    assert report["accepted"] is False
    assert report["signature"]["status"] == "untrusted_key_id"


def test_cli_rejects_modified_export_even_with_trusted_signer(tmp_path):
    payload, public = _signed_export()
    payload["tenant_id"] = "demo-bank-b"
    export_file, keyring_file = tmp_path / "export.json", tmp_path / "trusted-keys.json"
    export_file.write_text(json.dumps(payload), encoding="utf-8")
    keyring_file.write_text(json.dumps({"audit-key-2026": public}), encoding="utf-8")
    report = verify_files(str(export_file), str(keyring_file))
    assert report["accepted"] is False
    assert report["signature"]["status"] == "payload_digest_mismatch"


def test_cli_rejects_symlinked_export(tmp_path, capsys):
    payload, public = _signed_export()
    real_file = tmp_path / "real.json"
    real_file.write_text(json.dumps(payload), encoding="utf-8")
    export_link = tmp_path / "export.json"
    export_link.symlink_to(real_file)
    keyring_file = tmp_path / "trusted-keys.json"
    keyring_file.write_text(json.dumps({"audit-key-2026": public}), encoding="utf-8")
    assert main([str(export_link), "--trusted-keyring", str(keyring_file)]) == 2
    assert json.loads(capsys.readouterr().out)["status"] == "input_error"


def test_cli_rejects_revoked_signer_from_trusted_keyring(tmp_path):
    payload, public = _signed_export()
    export_file, keyring_file = tmp_path / "export.json", tmp_path / "trusted-keys.json"
    export_file.write_text(json.dumps(payload), encoding="utf-8")
    keyring_file.write_text(
        json.dumps({"audit-key-2026": {"public_key": public, "status": "revoked"}}),
        encoding="utf-8",
    )
    report = verify_files(str(export_file), str(keyring_file))
    assert report["accepted"] is False
    assert report["signature"]["status"] == "revoked_key"


def test_cli_accepts_active_metadata_keyring_entry(tmp_path):
    payload, public = _signed_export()
    export_file, keyring_file = tmp_path / "export.json", tmp_path / "trusted-keys.json"
    export_file.write_text(json.dumps(payload), encoding="utf-8")
    keyring_file.write_text(
        json.dumps({"audit-key-2026": {"public_key": public, "status": "active"}}),
        encoding="utf-8",
    )
    report = verify_files(str(export_file), str(keyring_file))
    assert report["accepted"] is True
    assert report["signature"]["status"] == "verified"


def test_cli_rejects_unknown_key_status(tmp_path):
    payload, public = _signed_export()
    export_file, keyring_file = tmp_path / "export.json", tmp_path / "trusted-keys.json"
    export_file.write_text(json.dumps(payload), encoding="utf-8")
    keyring_file.write_text(
        json.dumps({"audit-key-2026": {"public_key": public, "status": "pending"}}),
        encoding="utf-8",
    )
    report = verify_files(str(export_file), str(keyring_file))
    assert report["accepted"] is False
    assert report["signature"]["status"] == "invalid_trusted_key"
