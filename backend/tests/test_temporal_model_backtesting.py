import pytest

from app.ai.model_validation import temporal_backtest


def test_temporal_backtest_reports_window_metrics_and_deltas():
    labels = [0, 1] * 20 + [0, 1] * 20
    scores = [0.1, 0.9] * 20 + [0.8, 0.2] * 20
    periods = ["2026-01"] * 40 + ["2026-02"] * 40
    report = temporal_backtest(labels, scores, periods, min_period_size=20)
    assert report["diagnostic_only"] is True
    assert report["automated_decision_allowed"] is False
    assert [row["period"] for row in report["windows"]] == ["2026-01", "2026-02"]
    assert report["windows"][0]["metrics"]["accuracy"]["period"] == 1.0
    assert report["windows"][1]["metrics"]["accuracy"]["period"] == 0.0
    assert report["max_absolute_delta_from_baseline"]["accuracy"] == 0.5


def test_temporal_backtest_suppresses_small_windows():
    labels = [0, 1] * 10 + [0, 1] * 2
    scores = [0.1, 0.9] * 10 + [0.1, 0.9] * 2
    periods = ["large"] * 20 + ["small"] * 4
    report = temporal_backtest(labels, scores, periods, min_period_size=10)
    assert [row["period"] for row in report["windows"]] == ["large"]
    assert report["suppressed_windows"] == [{"period": "small", "count": 4}]


@pytest.mark.parametrize("labels,scores,periods", [
    ([0, 1], [0.1], ["a", "a"]),
    ([0, 1], [0.1, 0.9], ["a"]),
    ([0, 1], [0.1, 0.9], ["a", ""]),
])
def test_temporal_backtest_rejects_malformed_inputs(labels, scores, periods):
    with pytest.raises(ValueError):
        temporal_backtest(labels, scores, periods, min_period_size=2)


def test_temporal_backtest_rejects_too_small_minimum():
    with pytest.raises(ValueError):
        temporal_backtest([0, 1], [0.1, 0.9], ["a", "a"], min_period_size=1)
