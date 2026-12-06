# P1 — Labelled DLP evaluation harness

A standard-library-only evaluator now computes a confusion matrix and aggregate precision, recall, specificity, F1 and accuracy for a caller-supplied labelled JSONL corpus.

## Input format

Each UTF-8 JSONL record must contain exactly two fields:

```json
{"text":"Synthetic customer contact demo@example.test","contains_sensitive":true}
{"text":"Routine branch opening checklist","contains_sensitive":false}
```

The `contains_sensitive` label must be independently assigned by an authorized reviewer. Do not label examples based on the redactor's output.

## Run

From the repository root:

```bash
python tools/dlp_evaluate.py --input /secure/path/approved-labelled-corpus.jsonl
```

The tool enforces a 10 MiB input cap, 100,000-record cap and 1 MiB per-text cap. It prints aggregate metrics and confusion counts only; it does not print or persist input text or per-record results. Store sensitive corpora only in institution-approved controlled environments. Do not commit real personal data, secrets, or customer records to this repository.

## Measurement semantics

A record is counted as detected when `redact_unstructured_text(text)` changes the input. This measures the behavior of the current redactor on the supplied labels; it is not a semantic classifier. Precision/recall are only meaningful if labels are independently reviewed and the corpus is representative, stratified, and governed. A redacted string may still contain sensitive data, and a changed string is not proof that all sensitive spans were removed.

The existing 16-positive/10-negative synthetic fixtures are regression examples, not an institutional benchmark. No real corpus or production precision/recall result is claimed by this change. Reviewers should report corpus provenance, label agreement, language/script, sensitive-data category, false-positive/negative examples under secure handling, and confidence intervals in the institution's separate evidence package.
