# P0: Independent portable audit-export verification CLI

The offline verifier is read-only. It accepts a portable export and a separate,
out-of-band trusted keyring. It does not fetch keys, access the database, mutate
audit records, or contact external services.

## Trusted keyring

Create a JSON file through an independently controlled key-distribution process.
Map each approved signer key ID to its base64-encoded raw 32-byte Ed25519 public key:

```json
{
  "audit-key-2026": "BASE64_ENCODED_RAW_ED25519_PUBLIC_KEY"
}
```

Do not copy a public key from the export into this keyring and then treat it as
trusted. The key ID must be approved through the institution's key-custody
process. Protect the keyring file from unapproved modification.

### Key status and revocation

For managed trust records, use an explicit status object:

```json
{
  "audit-key-2026": {
    "public_key": "BASE64_ENCODED_RAW_ED25519_PUBLIC_KEY",
    "status": "active"
  },
  "audit-key-2025": {
    "public_key": "BASE64_ENCODED_OLD_ED25519_PUBLIC_KEY",
    "status": "revoked"
  }
}
```

Only `active` entries are accepted. A `revoked` key is rejected even when its
signature is cryptographically valid; unknown statuses fail closed. Existing
string-valued entries remain supported for backward compatibility and are
treated as active, so migrate legacy keyrings to explicit status objects as
part of controlled key rotation. Preserve revoked public keys and revocation
records for historical investigation; never reuse a key ID. Distribute updated
keyrings out-of-band under dual control and retain a signed change record.

## Run

From the backend directory, with backend dependencies installed:

```bash
python -m app.scripts.verify_audit_export ./audit-export.json \
  --trusted-keyring ./trusted-audit-keys.json
```

Exit codes:
- `0`: tenant-scoped chain verification and signature verification both passed
- `1`: export was readable, but verification failed or signer is untrusted
- `2`: input, format, size, or filesystem safety error

The JSON report includes chain status, tenant ID, verified event count, last
verified hash, signature status and key ID. Event bodies are not printed.

The CLI rejects symlink inputs and caps the export at 64 MiB and keyring at
1 MiB. Keep exports and keyrings in access-controlled locations and preserve
the report with the independently retained evidence register.

## Limitations

A successful result proves only that the supplied export is internally
consistent and signed by the private key corresponding to the trusted public
key supplied by the operator. It does not prove export completeness, source
database integrity, correct key custody, signer authorization, trusted time,
WORM/Object Lock, legal admissibility, or regulatory compliance. Independent
key custody, revocation/rotation policy, external immutable retention and
institutional acceptance remain mandatory.
