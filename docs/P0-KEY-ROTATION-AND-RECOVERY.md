# P0 — KMS/HSM key rotation and recovery runbook

This runbook is an operator checklist. It does not rotate a customer key or access
any institution's KMS/HSM. Execute only under an approved change ticket.

## Preconditions
- Named key custodian and independent approver.
- Institution-approved KMS/HSM and key policy; no exportable plaintext key material.
- Tested application compatibility and documented key identifiers.
- Backup/restore test environment and incident rollback owner.
- Maintenance window, alerting, audit destination and customer approval.

## Rotation sequence
1. Create a new key version in the approved KMS/HSM; preserve old key for decrypt-only.
2. Record key ID/version, policy digest, operator, approver and change ticket (never key bytes).
3. Verify service identity can use the new key and cannot administer/delete keys.
4. Encrypt a synthetic canary and decrypt it with the new key.
5. Re-encrypt a bounded test backup; verify authenticated decrypt and restore.
6. Promote new key for writes; retain old version for historical decrypt under policy.
7. Verify audit events, alerting and failed-access behavior.
8. After retention and recovery sign-off, schedule old key retirement under dual control.

## Recovery drill
- Restore a synthetic encrypted backup in an isolated _restore_test database.
- Verify archive authentication before restore, schema migrations, tenant RLS,
  row counts, foreign keys and application-level invariants.
- Record measured RPO/RTO only from timestamps in the executed drill.
- Do not remove old key versions until every retained backup is decryptable or expired.

## Evidence required for P0 acceptance
Signed change ticket, KMS/HSM audit export, dual-control approvals, canary result,
restore report, key-version mapping, incident rollback proof and independent review.
