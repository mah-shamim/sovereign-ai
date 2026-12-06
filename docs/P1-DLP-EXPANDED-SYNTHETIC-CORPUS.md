# P1 — Expanded synthetic DLP regression corpus

This corpus is a deterministic regression suite for the existing regex redactor, not a learned classifier or an institutional effectiveness study.

## Fixture coverage

- 16 positive fixtures: email, Bangladesh phone in Bangla and ASCII formats, long numeric identifiers in Bangla and ASCII digits, AWS access-key ID, GitHub/Slack/Google credential formats, Stripe-style live/test secret formats, multiline PEM private-key block, Bearer token, and labelled API/refresh/client secrets.
- 10 negative/near-miss fixtures: ordinary text, short account/reference numbers, incomplete email, malformed provider token formats, short Bearer value, and incomplete PEM block.

Each positive asserts its known marker is absent after redaction and a redaction marker is present. Each negative asserts exact input preservation.

## Interpretation and limits

These fixtures establish only that the current known patterns remain covered. The denominator is deliberately small and hand-authored; zero false positives on ten negatives is not a population false-positive rate, and 100% fixture detection is not real-world recall. The regexes do not establish credential validity, detect arbitrary obfuscation, OCR image content, semantic PII, unknown secret formats, or context-dependent sensitive data. Production DLP acceptance still requires an approved representative bilingual corpus, independent annotation, stratified evaluation, and measured precision/recall with false-positive/negative review.
