"""Minimal in-process HTTP metrics with bounded label cardinality.

Only HTTP method, matched route template and status code are labels. Request
paths, query strings, headers, bodies, user IDs and tenant IDs are never stored.
"""
from collections import defaultdict
from threading import Lock


class HttpMetrics:
    def __init__(self):
        self._lock = Lock()
        self._counts = defaultdict(int)
        self._duration_sum = defaultdict(float)

    def observe(self, method: str, route: str, status: int, duration_seconds: float) -> None:
        # Callers must pass a framework route template, never a raw URL.
        method_label = method.upper() if method.upper() in {
            "GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"
        } else "OTHER"
        route_label = route if isinstance(route, str) and route.startswith("/") and len(route) <= 256 else "__other__"
        status_value = int(status)
        status_label = str(status_value if 100 <= status_value <= 599 else 500)
        key = (method_label, route_label, status_label)
        with self._lock:
            self._counts[key] += 1
            self._duration_sum[key] += max(0.0, float(duration_seconds))

    def render(self) -> str:
        with self._lock:
            counts = dict(self._counts)
            durations = dict(self._duration_sum)
        lines = [
            "# HELP sovereign_http_requests_total Total HTTP requests, excluding the metrics scrape endpoint.",
            "# TYPE sovereign_http_requests_total counter",
        ]
        for (method, route, status), count in sorted(counts.items()):
            labels = f'method="{_escape(method)}",route="{_escape(route)}",status="{status}"'
            lines.append(f"sovereign_http_requests_total{{{labels}}} {count}")
        lines.extend([
            "# HELP sovereign_http_request_duration_seconds_sum Sum of observed HTTP request durations.",
            "# TYPE sovereign_http_request_duration_seconds_sum counter",
        ])
        for (method, route, status), value in sorted(durations.items()):
            labels = f'method="{_escape(method)}",route="{_escape(route)}",status="{status}"'
            lines.append(f"sovereign_http_request_duration_seconds_sum{{{labels}}} {value:.9f}")
        return "\n".join(lines) + "\n"


def _escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')


http_metrics = HttpMetrics()
