"""Minimal in-process HTTP metrics with bounded label cardinality.

Only HTTP method, matched route template and status code are labels. Request
paths, query strings, headers, bodies, user IDs and tenant IDs are never stored.
"""
from collections import defaultdict
import math
from threading import Lock


class HttpMetrics:
    # Fixed buckets keep the series count bounded and support percentile alerts.
    _LATENCY_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)
    _MAX_SERIES = 512

    def __init__(self):
        self._lock = Lock()
        self._counts = defaultdict(int)
        self._duration_sum = defaultdict(float)
        self._duration_bucket_counts = defaultdict(int)

    def observe(self, method: str, route: str, status: int, duration_seconds: float) -> None:
        # Callers must pass a framework route template, never a raw URL.
        method_label = method.upper() if method.upper() in {
            "GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"
        } else "OTHER"
        route_label = route if isinstance(route, str) and route.startswith("/") and len(route) <= 256 else "__other__"
        status_value = int(status)
        status_label = str(status_value if 100 <= status_value <= 599 else 500)
        key = (method_label, route_label, status_label)
        if isinstance(duration_seconds, bool):
            raise ValueError("duration_seconds must be a finite non-negative number")
        try:
            duration = float(duration_seconds)
        except (TypeError, ValueError, OverflowError):
            raise ValueError("duration_seconds must be a finite non-negative number") from None
        if not math.isfinite(duration) or duration < 0:
            raise ValueError("duration_seconds must be a finite non-negative number")
        with self._lock:
            # Bound the total number of distinct label combinations, not only
            # the length of each route label. Overflow is aggregated into one
            # fixed series so attacker-controlled route templates cannot grow
            # the in-process metrics maps without limit.
            if key not in self._counts and len(self._counts) >= self._MAX_SERIES - 1:
                key = ("OTHER", "__overflow__", "500")
            self._counts[key] += 1
            self._duration_sum[key] += duration
            for boundary in self._LATENCY_BUCKETS:
                if duration <= boundary:
                    self._duration_bucket_counts[(key, boundary)] += 1

    def render(self) -> str:
        with self._lock:
            counts = dict(self._counts)
            durations = dict(self._duration_sum)
            buckets = dict(self._duration_bucket_counts)
        lines = [
            "# HELP sovereign_http_requests_total Total HTTP requests, excluding the metrics scrape endpoint.",
            "# TYPE sovereign_http_requests_total counter",
        ]
        for (method, route, status), count in sorted(counts.items()):
            labels = f'method="{_escape(method)}",route="{_escape(route)}",status="{status}"'
            lines.append(f"sovereign_http_requests_total{{{labels}}} {count}")
        lines.extend([
            "# HELP sovereign_http_request_duration_seconds Request duration histogram.",
            "# TYPE sovereign_http_request_duration_seconds histogram",
        ])
        for key in sorted(counts):
            method, route, status = key
            base_labels = f'method="{_escape(method)}",route="{_escape(route)}",status="{status}"'
            for boundary in self._LATENCY_BUCKETS:
                count = buckets.get((key, boundary), 0)
                lines.append(
                    f'sovereign_http_request_duration_seconds_bucket{{{base_labels},le="{boundary:g}"}} {count}'
                )
            lines.append(
                f'sovereign_http_request_duration_seconds_bucket{{{base_labels},le="+Inf"}} {counts[key]}'
            )
            lines.append(f"sovereign_http_request_duration_seconds_count{{{base_labels}}} {counts[key]}")
            lines.append(
                f"sovereign_http_request_duration_seconds_sum{{{base_labels}}} {durations.get(key, 0.0):.9f}"
            )
        return "\n".join(lines) + "\n"


def _escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')


http_metrics = HttpMetrics()
