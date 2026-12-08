from app.core.http_metrics import HttpMetrics


def test_metrics_use_only_explicit_route_template_and_aggregate():
    metrics = HttpMetrics()
    metrics.observe("get", "/api/v1/accounts/{account_id}", 200, 0.25)
    metrics.observe("GET", "/api/v1/accounts/{account_id}", 200, 0.5)
    rendered = metrics.render()
    assert 'route="/api/v1/accounts/{account_id}"' in rendered
    assert 'method="GET",route="/api/v1/accounts/{account_id}",status="200"} 2' in rendered
    assert "0.750000000" in rendered


def test_metrics_escape_label_values_and_never_infer_raw_path():
    metrics = HttpMetrics()
    metrics.observe("GET", '/safe/"route"\\name', 500, 0.1)
    rendered = metrics.render()
    assert '\\\"route\\\"' in rendered
    assert "sovereign_http_requests_total" in rendered


def test_metrics_do_not_expose_unobserved_or_sensitive_fields():
    metrics = HttpMetrics()
    metrics.observe("POST", "/api/v1/transfers", 202, 0.01)
    rendered = metrics.render()
    assert "tenant_id" not in rendered
    assert "email" not in rendered
    assert "Authorization" not in rendered
    assert "query" not in rendered


def test_metrics_bound_method_and_route_cardinality():
    metrics = HttpMetrics()
    metrics.observe("UNTRUSTED-CUSTOM-METHOD", "/" + "x" * 300, 999, 0.0)
    rendered = metrics.render()
    assert 'method="OTHER",route="__other__",status="500"' in rendered


def test_latency_histogram_is_cumulative_and_has_fixed_finite_buckets():
    metrics = HttpMetrics()
    metrics.observe("GET", "/health", 200, 0.02)
    metrics.observe("GET", "/health", 200, 0.3)
    metrics.observe("GET", "/health", 200, 3.0)
    rendered = metrics.render()
    assert '# TYPE sovereign_http_request_duration_seconds histogram' in rendered
    assert 'le="0.025"} 1' in rendered
    assert 'le="0.5"} 2' in rendered
    assert 'le="5"} 3' in rendered
    assert 'le="+Inf"} 3' in rendered
    assert 'sovereign_http_request_duration_seconds_count{method="GET",route="/health",status="200"} 3' in rendered


def test_latency_histogram_keeps_cardinality_bounded_for_long_requests():
    metrics = HttpMetrics()
    metrics.observe("GET", "/health", 200, 60.0)
    rendered = metrics.render()
    assert 'le="10"} 0' in rendered
    assert 'le="+Inf"} 1' in rendered



def test_metrics_cap_total_distinct_series_and_aggregate_overflow():
    metrics = HttpMetrics()
    for index in range(metrics._MAX_SERIES + 25):
        metrics.observe("GET", f"/route/{index}", 200, 0.01)
    rendered = metrics.render()
    request_series = [
        line for line in rendered.splitlines()
        if line.startswith("sovereign_http_requests_total{")
    ]
    assert len(request_series) == metrics._MAX_SERIES + 1
    assert 'method="OTHER",route="__overflow__",status="500"} 25' in rendered


def test_metrics_reject_non_finite_or_negative_durations():
    import pytest

    metrics = HttpMetrics()
    for value in (float("nan"), float("inf"), float("-inf"), -0.001, True):
        with pytest.raises(ValueError, match="finite non-negative"):
            metrics.observe("GET", "/health", 200, value)
