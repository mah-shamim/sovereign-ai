# P3 temporal backtesting diagnostics

The model-validation module now exposes `temporal_backtest` for comparing binary
prediction metrics across caller-supplied chronological periods.

## Reported diagnostics

- Per-period and pooled-baseline accuracy, precision, recall, F1, Brier score,
  and expected calibration error.
- Absolute per-metric deltas from the pooled baseline.
- Suppression of windows below a configurable minimum observation count.
- Explicit disclosure that period ordering and labels are caller-supplied.

## Safety and interpretation

This function evaluates labelled predictions; it does not train or change a
model, establish causality, certify fairness, or authorize release/activation.
A pooled baseline can hide subgroup disparities. Group fairness diagnostics
remain a separate assessment and small groups should not be exposed. Labels
must be representative and independently reviewed before institutional use.

The report is diagnostic only and always returns
`automated_decision_allowed: false`. It is not wired as an automatic model
registry activation gate; a future governed integration must persist the
dataset digest, evaluator version, report, reviewer decision, and independent
approval in the tenant-scoped governance audit.
