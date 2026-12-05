"""Verify one signed SIEM delivery JSON document and persist its idempotency key."""
import argparse
import json
import sys

from app.services.audit_siem_receiver import (
    DeliveryLedger, DeliveryRejected, load_trusted_keys, verify_delivery,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("payload", help="JSON delivery payload file, or - for stdin")
    parser.add_argument("--trusted-keys", required=True, help="JSON object mapping key IDs to base64 Ed25519 public keys")
    parser.add_argument("--ledger", required=True, help="Private SQLite idempotency ledger path")
    args = parser.parse_args()
    try:
        stream = sys.stdin if args.payload == "-" else open(args.payload, "r", encoding="utf-8")
        try:
            payload = json.load(stream)
        finally:
            if stream is not sys.stdin:
                stream.close()
        keys = load_trusted_keys(args.trusted_keys)
        signature = payload.get("signature", {}) if isinstance(payload, dict) else {}
        tenant = payload.get("tenant_id") if isinstance(payload, dict) else None
        event = payload.get("event", {}) if isinstance(payload, dict) else {}
        idem = f"sovereign-audit-{tenant}-{event.get('id')}" if tenant and isinstance(event, dict) and event.get("id") is not None else ""
        verified = verify_delivery(payload, keys, idem)
        result = DeliveryLedger(args.ledger).accept(verified)
        print(json.dumps(result, sort_keys=True))
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        # Never print the submitted event or untrusted response body.
        print(json.dumps({"status": "rejected", "reason": str(exc)[:120]}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
