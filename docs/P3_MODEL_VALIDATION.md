# P3 model validation toolkit

`app.ai.model_validation.validate_binary_predictions` provides deterministic,
model-agnostic diagnostics for already-labelled binary predictions:

- confusion matrix, precision, recall, specificity, F1 and accuracy;
- Brier score and expected calibration error;
- optional group selection-rate, true-positive-rate and false-positive-rate
  diagnostics when groups are explicitly supplied;
- suppression of groups below a configurable minimum sample count.

The evaluator rejects empty/misaligned samples, non-binary labels, non-finite or
out-of-range probabilities, invalid thresholds, and malformed group inputs.
It uses only the Python standard library.

## Important limitations

This is an offline evaluation utility, not a model registry, training pipeline,
independent model validation, temporal backtest or fairness certification.
Metrics are only as reliable as the labels and sample representativeness.
Group comparisons are diagnostic and may be misleading for small or imbalanced
samples. No metric output authorizes a financial decision: the report always
sets `automated_decision_allowed=false`. Human review and institution-approved
validation policy remain mandatory.
