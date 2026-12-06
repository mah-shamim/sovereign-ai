"""Deterministic validation metrics for binary decision-support models.

This module evaluates supplied, labelled predictions only. It does not train a
model, establish regulatory fitness, or authorize automated financial decisions.
"""
from __future__ import annotations

import math
from collections import defaultdict
from typing import Sequence


def _rate(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 6) if denominator else None


def validate_binary_predictions(
    y_true: Sequence[int],
    scores: Sequence[float],
    *,
    threshold: float = 0.5,
    groups: Sequence[str] | None = None,
    min_group_size: int = 20,
    calibration_bins: int = 10,
) -> dict:
    """Return classification, calibration and optional group diagnostic metrics.

    Group metrics are emitted only for explicitly supplied groups meeting the
    minimum sample size. They are diagnostics, not a fairness certification.
    """
    if not y_true or len(y_true) != len(scores):
        raise ValueError("y_true and scores must be non-empty and have equal length")
    if any(type(label) is not int or label not in (0, 1) for label in y_true):
        raise ValueError("y_true labels must be integer 0 or 1")
    if any(not math.isfinite(float(score)) or not 0 <= float(score) <= 1 for score in scores):
        raise ValueError("scores must be finite probabilities in [0, 1]")
    if not math.isfinite(threshold) or not 0 <= threshold <= 1:
        raise ValueError("threshold must be a finite value in [0, 1]")
    if type(min_group_size) is not int or min_group_size < 1:
        raise ValueError("min_group_size must be a positive integer")
    if type(calibration_bins) is not int or not 1 <= calibration_bins <= 100:
        raise ValueError("calibration_bins must be an integer from 1 to 100")
    if groups is not None and (len(groups) != len(y_true) or any(not isinstance(g, str) or not g.strip() for g in groups)):
        raise ValueError("groups must contain one non-empty string per observation")

    tp = fp = tn = fn = 0
    bins = [{"count": 0, "confidence": 0.0, "observed": 0} for _ in range(calibration_bins)]
    brier_total = 0.0
    group_rows: dict[str, list[tuple[int, int]]] = defaultdict(list)

    for index, (label, raw_score) in enumerate(zip(y_true, scores)):
        score = float(raw_score)
        predicted = int(score >= threshold)
        if predicted and label:
            tp += 1
        elif predicted:
            fp += 1
        elif label:
            fn += 1
        else:
            tn += 1
        brier_total += (score - label) ** 2
        bin_index = min(int(score * calibration_bins), calibration_bins - 1)
        bins[bin_index]["count"] += 1
        bins[bin_index]["confidence"] += score
        bins[bin_index]["observed"] += label
        if groups is not None:
            group_rows[groups[index]].append((label, predicted))

    calibration = []
    ece = 0.0
    for item in bins:
        count = item["count"]
        if not count:
            continue
        confidence = item["confidence"] / count
        observed = item["observed"] / count
        ece += (count / len(y_true)) * abs(confidence - observed)
        calibration.append({
            "count": count,
            "mean_score": round(confidence, 6),
            "observed_rate": round(observed, 6),
        })

    group_metrics = {}
    suppressed_groups = []
    if groups is not None:
        for name, rows in sorted(group_rows.items()):
            if len(rows) < min_group_size:
                suppressed_groups.append(name)
                continue
            gtp = sum(y == 1 and p == 1 for y, p in rows)
            gfp = sum(y == 0 and p == 1 for y, p in rows)
            gtn = sum(y == 0 and p == 0 for y, p in rows)
            gfn = sum(y == 1 and p == 0 for y, p in rows)
            group_metrics[name] = {
                "count": len(rows),
                "selection_rate": _rate(gtp + gfp, len(rows)),
                "true_positive_rate": _rate(gtp, gtp + gfn),
                "false_positive_rate": _rate(gfp, gfp + gtn),
            }

    def spread(key: str) -> float | None:
        values = [row[key] for row in group_metrics.values() if row[key] is not None]
        return round(max(values) - min(values), 6) if len(values) >= 2 else None

    total = len(y_true)
    return {
        "observations": total,
        "threshold": threshold,
        "confusion_matrix": {"true_positive": tp, "false_positive": fp,
                             "true_negative": tn, "false_negative": fn},
        "precision": _rate(tp, tp + fp),
        "recall": _rate(tp, tp + fn),
        "specificity": _rate(tn, tn + fp),
        "f1": (round((2 * tp) / (2 * tp + fp + fn), 6) if (2 * tp + fp + fn) else 0.0),
        "accuracy": round((tp + tn) / total, 6),
        "brier_score": round(brier_total / total, 6),
        "expected_calibration_error": round(ece, 6),
        "calibration_bins": calibration,
        "group_diagnostics": group_metrics,
        "suppressed_small_groups": suppressed_groups,
        "diagnostic_only": True,
        "automated_decision_allowed": False,
        "limitations": [
            "Metrics depend on the representativeness and correctness of supplied labels.",
            "Group metrics are diagnostics, not proof of fairness or absence of bias.",
            "Independent validation, temporal backtesting and governance review remain required.",
        ],
    }
