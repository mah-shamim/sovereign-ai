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
    assert '\\"route\\"' in rendered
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
