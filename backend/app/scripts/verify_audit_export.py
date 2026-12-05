"""Verify audit export hash chain and optional Ed25519 signature offline."""
import argparse
import json
from pathlib import Path

from app.core.audit_export import verify_audit_export
from app.core.audit_export_signature import verify_export_signature


def main():
    parser = argparse.ArgumentParser(description="Verify a Sovereign AI audit export offline")
    parser.add_argument("file", type=Path)
    parser.add_argument("--public-key-base64", help="Trusted Ed25519 public key (base64)")
    parser.add_argument("--allow-unsigned", action="store_true", help="Permit legacy unsigned exports")
    args = parser.parse_args()
    payload = json.loads(args.file.read_text(encoding="utf-8"))
    chain = verify_audit_export(payload)
    if payload.get("signature"):
        signature = (verify_export_signature(payload, args.public_key_base64)
                     if args.public_key_base64 else
                     {"valid": False, "status": "public_key_required"})
    else:
        signature = {"valid": False, "status": "missing"}
    result = {"chain": chain, "signature": signature}
    print(json.dumps(result, indent=2, sort_keys=True))
    chain_ok = chain["valid"] is True
    signature_ok = signature["valid"] is True
    unsigned_ok = args.allow_unsigned and signature["status"] == "missing"
    raise SystemExit(0 if chain_ok and (signature_ok or unsigned_ok) else 2)


if __name__ == "__main__":
    main()
