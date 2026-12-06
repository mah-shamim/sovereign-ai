# P1 synthetic DLP regression benchmark

## Scope

This repository includes a small, deterministic regression corpus for the regex baseline in `app.security.data_controls.redact_unstructured_text`. It contains 11 synthetic positive fixtures covering email, Bangla mobile, long numeric identifier, AWS key ID, GitHub token, Slack token, Google API key, Stripe-style payment secret, multiline PEM private key, Bearer token and a labelled secret. Six negative fixtures cover ordinary prose and selected near misses.

## CI assertions

- Every positive fixture's known secret marker must be absent after redaction.
- Every positive output must contain a redaction marker.
- Every negative fixture must remain byte-for-byte unchanged.
- Fixture denominators are asserted so corpus scope changes are reviewed.

## Interpretation

The fixture set is deliberately tiny and synthetic. Its expected 11/11 fixture detection and 0/6 fixture false positives are regression-test outcomes only—not statistically meaningful precision/recall estimates, not a claim about real-world performance, and not evidence for production DLP acceptance. It contains no real customer records or live credentials.

Before institutional acceptance, build a legally approved, representative and independently labelled Bangla/English corpus across document types, OCR quality, obfuscation and tenant-specific identifiers. Report per-class precision, recall, false-positive/negative rates, confidence intervals and reviewer adjudication; preserve dataset provenance and approval evidence. Human review and secret revocation/rotation remain necessary.
