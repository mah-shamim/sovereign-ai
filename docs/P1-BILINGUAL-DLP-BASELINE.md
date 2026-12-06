# P1 bilingual DLP baseline — coverage and limits

The baseline redactor now detects common English credential labels (including API/private keys and Bearer tokens), email addresses, Bangladesh mobile numbers written with ASCII or Bangla digits, and long numeric identifiers written with either digit set.

## Use

Call `redact_unstructured_text(text)` before storing or sending supported unstructured text to a downstream component. The function rejects non-text input and returns a transformed string.

## Security boundary

This is a deterministic regex baseline, not a complete DLP engine. It does not reliably detect names, addresses, account numbers of every format, images, OCR errors, obfuscated secrets, arbitrary national identifiers, or context-dependent sensitive data. It can also redact benign long digit sequences. Do not treat a clean output as proof of absence of PII. Production ingestion must combine approved classifiers/rules, file-type-aware scanning, representative Bangla/English test corpora, false-positive/false-negative measurement, human escalation, and tenant-scoped audit evidence.

No real customer data is used by tests. Test values are synthetic.
