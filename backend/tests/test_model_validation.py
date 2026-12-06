import pytest

from app.ai.model_validation import validate_binary_predictions


def test_binary_metrics_and_calibration_are_deterministic():
    report = validate_binary_predictions([1, 0, 1, 0], [0.9, 0.8, 0.7, 0.1])
    assert report["observations"] == 4
    assert report["confusion_matrix"] == {
        "true_positive": 2, "false_positive": 1,
        "true_negative": 1, "false_negative": 0,
    }
    assert report["precision"] == pytest.approx(2 / 3)
    assert report["recall"] == 1.0
    assert report["specificity"] == 0.5
    assert report["automated_decision_allowed"] is False
    assert report["diagnostic_only"] is True


def test_group_metrics_are_opt_in_and_small_groups_suppressed():
    labels = [1, 0] * 10 + [1, 0] * 2
    scores = [0.9, 0.9] * 10 + [0.9, 0.1] * 2
    groups = ["group-a"] * 20 + ["small-group"] * 4
    report = validate_binary_predictions(labels, scores, groups=groups, min_group_size=10)
    assert set(report["group_diagnostics"]) == {"group-a"}
    assert report["suppressed_small_groups"] == ["small-group"]
    assert report["group_diagnostics"]["group-a"]["false_positive_rate"] == 1.0


@pytest.mark.parametrize(
    "labels,scores,kwargs",
    [
        ([], [], {}),
        ([1], [0.2, 0.3], {}),
        ([2], [0.2], {}),
        ([True], [0.2], {}),
        ([1], [float("nan")], {}),
        ([1], [1.1], {}),
        ([1], [0.2], {"threshold": 2}),
        ([1], [0.2], {"groups": []}),
        ([1], [0.2], {"min_group_size": 0}),
        ([1], [0.2], {"calibration_bins": 101}),
    ],
)
def test_invalid_validation_inputs_fail_closed(labels, scores, kwargs):
    with pytest.raises(ValueError):
        validate_binary_predictions(labels, scores, **kwargs)


def test_empty_class_denominators_are_reported_as_null():
    report = validate_binary_predictions([0, 0], [0.1, 0.2])
    assert report["recall"] is None
    assert report["specificity"] == 1.0
    assert report["f1"] == 0.0
