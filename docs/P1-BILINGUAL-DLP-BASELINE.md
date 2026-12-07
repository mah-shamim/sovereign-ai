# P1 bilingual DLP baseline — coverage and limits

The deterministic baseline detects:
- Common English credential labels and Bearer tokens
- Compact three-part JWT-shaped values even when they appear outside an Authorization Bearer header
- Recognizable AWS access-key IDs, GitHub token prefixes, Slack token prefixes, Google API-key prefixes and Stripe-style live/test secret prefixes
- PEM private-key blocks spanning multiple lines
- Email addresses and Bangladesh mobile numbers in ASCII or Bangla digits
- Long numeric identifiers written with either digit set

## Use

Call `redact_unstructured_text(text)` before storing or sending supported unstructured text to a downstream component. The function rejects non-text input and returns a transformed string. Provider-specific patterns are format heuristics; they do not validate whether a credential is active.

## Security boundary

This is a deterministic regex baseline, not a complete DLP engine. It does not reliably detect names, addresses, account numbers of every format, images, OCR errors, obfuscated or split secrets, arbitrary national identifiers, or context-dependent sensitive data. It can also redact benign strings that resemble known token formats or long digit sequences. Do not treat a clean output as proof of absence of PII or secrets.

Production ingestion must combine approved classifiers/rules, file-type-aware scanning, representative Bangla/English test corpora, false-positive/false-negative measurement, human escalation, secret rotation/revocation procedures, and tenant-scoped audit evidence. Keep patterns narrowly scoped and review false positives before expanding them.

No real customer data or live credentials are used by tests. Test values are synthetic.
