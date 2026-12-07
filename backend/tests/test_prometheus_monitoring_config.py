from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_prometheus_scrapes_api_metrics_without_exposing_listener_publicly():
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    config = (ROOT / "config/prometheus/prometheus.yml").read_text(encoding="utf-8")
    assert 'profiles: ["monitoring"]' in compose
    assert '127.0.0.1:9090:9090' in compose
    assert 'targets: ["api:8000"]' in config
    assert "metrics_path: /metrics" in config


def test_prometheus_alerts_use_only_metrics_exported_by_api():
    alerts = (ROOT / "config/prometheus/alerts.yml").read_text(encoding="utf-8")
    assert "SovereignAPIUnreachable" in alerts
    assert "sovereign_http_requests_total" in alerts
    assert "sovereign_http_request_duration_seconds_bucket" in alerts
    assert "histogram_quantile" in alerts
    assert "sovereign_http_request_duration_seconds_sum" not in alerts
    assert "tenant_id" not in alerts
    assert "Authorization" not in alerts
