"""Independent, read-only verifier for portable signed audit exports."""
import argparse
import json
import sys
from pathlib import Path

from app.core.audit_export import verify_audit_export
from app.core.audit_export_signature import verify_export_signature

MAX_EXPORT_BYTES = 64 * 1024 * 1024
MAX_KEYRING_BYTES = 1024 * 1024


def _read_json(path: str, maximum: int):
    target = Path(path)
    if target.is_symlink() or not target.is_file():
        raise ValueError(f"Input must be a regular non-symlink file: {path}")
    if target.stat().st_size > maximum:
        raise ValueError(f"Input exceeds the {maximum}-byte safety limit: {path}")
    with target.open("r", encoding="utf-8") as stream:
        return json.load(stream)


def verify_files(export_path: str, keyring_path: str) -> dict:
    payload = _read_json(export_path, MAX_EXPORT_BYTES)
    keyring = _read_json(keyring_path, MAX_KEYRING_BYTES)
    if not isinstance(keyring, dict) or not keyring:
        raise ValueError("Trusted keyring must be a non-empty JSON object")

    signature = payload.get("signature") if isinstance(payload, dict) else None
    key_id = signature.get("key_id") if isinstance(signature, dict) else None
    if not isinstance(key_id, str) or not key_id:
        signature_result = {"valid": False, "status": "missing_or_invalid_key_id"}
    elif key_id not in keyring:
        signature_result = {"valid": False, "status": "untrusted_key_id", "key_id": key_id}
    else:
        trusted_entry = keyring[key_id]
        # Legacy string entries remain supported. New entries can explicitly
        # revoke a signer without deleting its historical trust record.
        if isinstance(trusted_entry, str):
            public_key = trusted_entry
            key_status = "active"
        elif isinstance(trusted_entry, dict):
            public_key = trusted_entry.get("public_key")
            key_status = trusted_entry.get("status")
        else:
            public_key = None
            key_status = None

        if key_status == "revoked":
            signature_result = {"valid": False, "status": "revoked_key", "key_id": key_id}
        elif key_status != "active" or not isinstance(public_key, str) or not public_key:
            signature_result = {"valid": False, "status": "invalid_trusted_key", "key_id": key_id}
        else:
            signature_result = verify_export_signature(payload, public_key)

    chain_result = verify_audit_export(payload)
    accepted = chain_result.get("valid") is True and signature_result.get("valid") is True
    return {"accepted": accepted, "chain": chain_result, "signature": signature_result,
            "trust_source": "external_keyring_file"}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify a signed tenant-scoped audit export using an external trusted keyring."
    )
    parser.add_argument("export", help="Path to the portable audit export JSON")
    parser.add_argument("--trusted-keyring", required=True,
                        help="Out-of-band JSON mapping key_id to base64 Ed25519 public key")
    args = parser.parse_args(argv)
    try:
        report = verify_files(args.export, args.trusted_keyring)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"accepted": False, "status": "input_error", "error": str(exc)}))
        return 2
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    return 0 if report["accepted"] else 1


if __name__ == "__main__":
    sys.exit(main())
