# SIEM receiver verification and replay protection

The sender outbox provides at-least-once delivery. A receiving SIEM gateway must independently verify the Ed25519 signature and durably deduplicate the sender's stable `Idempotency-Key`; HTTP 2xx alone is not proof of evidence integrity or immutable retention.

## Reference verifier

The repository includes a receiver-side verification library and a one-message CLI:

```bash
# trusted-public-keys.json is distributed out-of-band and maps key IDs to
# base64-encoded raw 32-byte Ed25519 public keys.
python -m app.scripts.verify_siem_delivery delivery.json \
  --trusted-keys /run/secrets/audit-trusted-public-keys.json \
  --ledger /var/lib/sovereign-siem/accepted-deliveries.sqlite3
```

Use `-` as the payload argument to read JSON from standard input. The CLI returns exit code 0 for a newly accepted or already accepted identical delivery, and 2 for rejected input. It does not print event contents.

The verifier checks:
- Exact payload format and required tenant/event/delivery identifiers.
- Tenant ID equality between the envelope and event.
- Idempotency key equality with `sovereign-audit-{tenant_id}-{event_id}`.
- Trusted `key_id`, Ed25519 signature, and canonical payload SHA-256 digest.
- Durable duplicate handling: an identical retry is `duplicate`; reuse of an idempotency key with a different payload is rejected as a conflict.

## Operational security

- Keep the trusted public-key file and SQLite ledger outside the application image; mount them read-only (keys) and on private persistent storage (ledger).
- Distribute public keys through an independently authenticated channel. Rotate by adding the new key ID before switching the sender; retain old public keys for historical verification.
- Back up the ledger with access controls and test restore. SQLite deduplication is a reference implementation, not a clustered/high-availability ledger.
- A production receiver should use a durable shared database with transactional unique constraints, authenticated ingress (mTLS or gateway authentication), bounded request size, rate limits, monitoring and incident alerting.
- This verifier does not provide WORM/Object Lock, trusted timestamps, external key custody, transport authentication, or full audit-chain verification. Verify the tenant's exported hash chain independently where required.
- Do not treat successful signature verification as proof that the sending institution's event was truthful; it proves integrity and signer possession relative to the trusted public key.
