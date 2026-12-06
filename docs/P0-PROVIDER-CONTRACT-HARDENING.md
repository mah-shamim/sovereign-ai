# P0 provider contract boundary hardening

The provider-neutral Bangladesh contract model is metadata validation only. This increment tightens the boundary before any future adapter is considered:

- Provider codes and contract versions use bounded identifiers.
- Sandbox URLs must be HTTPS and cannot carry embedded credentials, query strings, or fragments.
- Secret references must be non-empty `secret://`, `vault://`, or `kms://` URIs with a resource path; raw values and URI query/fragment data are rejected.
- Capabilities must be a non-empty tuple of unique enum values.
- HTTP header names are checked against the HTTP token grammar; header injection and duplicate idempotency/signature header names are rejected.
- Clock skew must be an integer in the configured 1–900 second range.
- Payment-envelope fields are type-checked; currency is ASCII ISO-style three-letter syntax; idempotency keys are bounded printable ASCII.

This does **not** resolve secret references, connect to providers, validate actual provider schemas, perform mTLS, verify webhook signatures, or submit/settle payments. Live access remains blocked until institution-specific signed agreement, sandbox UAT, security approval, and production approval evidence exist. A syntactically valid reference is not proof that a secret manager is institution-approved or that its target secret exists.
