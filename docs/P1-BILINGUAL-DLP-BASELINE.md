# P1 bilingual DLP baseline — coverage and limits

The deterministic baseline detects:
- Common English credential labels and Bearer tokens
- Compact three-part JWT-shaped values even when they appear outside an Authorization Bearer header
- Recognizable AWS access-key IDs, GitHub token prefixes, Slack token prefixes, Google API-key prefixes and Stripe-style live/test secret prefixes
- PEM private-key blocks spanning multiple lines
- Email addresses and Bangladesh mobile numbers in ASCII or Bangla digits, including common space/hyphen-separated forms
- Long numeric identifiers written with either digit set

## Ingestion enforcement boundary

The asynchronous document worker calls `redact_unstructured_text` before chunking output is sent to the embedding provider and before derived chunks are persisted. The original extracted source remains in the tenant-scoped document record to preserve evidence fidelity and authorized review. Consequently, source-document access remains sensitive-data access and must continue to be protected by tenant RLS, document ACLs, encryption, retention and audit controls. This transform protects only derived retrieval chunks and embeddings; it does not sanitize the original source.

The transform is deterministic and may change chunk text and retrieval results. Re-indexing after a rule update changes derived chunk content; it does not rewrite the original document. The worker tests verify the redaction boundary using synthetic fixtures.

## Security boundary

This is a deterministic regex baseline, not a complete DLP engine. It does not reliably detect names, addresses, account numbers of every format, images, OCR errors, obfuscated or split secrets, arbitrary national identifiers, or context-dependent sensitive data. It can also redact benign strings that resemble known token formats or long digit sequences. Do not treat a clean output as proof of absence of PII or secrets.

Production ingestion must combine approved classifiers/rules, file-type-aware scanning, representative Bangla/English test corpora, false-positive/false-negative measurement, human escalation, secret rotation/revocation procedures, and tenant-scoped audit evidence. Keep patterns narrowly scoped and review false positives before expanding them.

No real customer data or live credentials are used by tests. Test values are synthetic.
