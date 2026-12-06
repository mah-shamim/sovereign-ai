"""Aggregate evaluation helpers for explicitly labelled DLP corpora.

A text is counted as detected when the configured redactor changes it. This
measures only this redactor's observable behavior on the supplied labels.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from app.security.data_controls import redact_unstructured_text


def evaluate_dlp_cases(cases: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    tp = fp = tn = fn = 0
    total = 0
    for index, case in enumerate(cases):
        if not isinstance(case, Mapping):
            raise ValueError(f"case {index + 1} must be an object")
        text = case.get("text")
        label = case.get("contains_sensitive")
        if not isinstance(text, str):
            raise ValueError(f"case {index + 1} text must be a string")
        if not isinstance(label, bool):
            raise ValueError(f"case {index + 1} contains_sensitive must be boolean")
        detected = redact_unstructured_text(text) != text
        if label and detected:
            tp += 1
        elif label:
            fn += 1
        elif detected:
            fp += 1
        else:
            tn += 1
        total += 1

    if total == 0:
        raise ValueError("at least one labelled case is required")

    def ratio(numerator: int, denominator: int) -> float | None:
        return round(numerator / denominator, 6) if denominator else None

    precision = ratio(tp, tp + fp)
    recall = ratio(tp, tp + fn)
    specificity = ratio(tn, tn + fp)
    f1 = (round(2 * precision * recall / (precision + recall), 6)
          if precision is not None and recall is not None and precision + recall else None)
    return {
        "cases": total,
        "confusion_matrix": {"true_positive": tp, "false_positive": fp,
                             "true_negative": tn, "false_negative": fn},
        "metrics": {
            "precision": precision,
            "recall": recall,
            "specificity": specificity,
            "f1": f1,
            "accuracy": ratio(tp + tn, total),
        },
        "interpretation": "Observed only on the supplied labelled corpus; not a population or production effectiveness estimate.",
    }
