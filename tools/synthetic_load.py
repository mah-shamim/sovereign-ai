#!/usr/bin/env python3
"""Bounded, localhost-only synthetic GET load probe. Never use against production."""
from __future__ import annotations

import argparse
import json
import statistics
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass, asdict


MAX_CONCURRENCY = 20
MAX_DURATION_SECONDS = 60
MAX_REQUESTS = 1000
MAX_TIMEOUT_SECONDS = 5
ALLOWED_HOSTS = {"localhost", "127.0.0.1", "::1"}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@dataclass(frozen=True)
class ProbeConfig:
    url: str
    concurrency: int = 5
    duration_seconds: int = 10
    max_requests: int = 100
    timeout_seconds: int = 3


def validate_config(config: ProbeConfig) -> None:
    parsed = urllib.parse.urlsplit(config.url)
    if parsed.scheme != "http" or parsed.hostname not in ALLOWED_HOSTS:
        raise ValueError("target must be an http URL on localhost, 127.0.0.1 or ::1")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("credentials in target URL are forbidden")
    if not parsed.port and parsed.port is not None:
        raise ValueError("invalid target port")
    if not 1 <= config.concurrency <= MAX_CONCURRENCY:
        raise ValueError(f"concurrency must be 1..{MAX_CONCURRENCY}")
    if not 1 <= config.duration_seconds <= MAX_DURATION_SECONDS:
        raise ValueError(f"duration must be 1..{MAX_DURATION_SECONDS} seconds")
    if not 1 <= config.max_requests <= MAX_REQUESTS:
        raise ValueError(f"max requests must be 1..{MAX_REQUESTS}")
    if not 1 <= config.timeout_seconds <= MAX_TIMEOUT_SECONDS:
        raise ValueError(f"timeout must be 1..{MAX_TIMEOUT_SECONDS} seconds")


def _request(url: str, timeout: int) -> dict:
    opener = urllib.request.build_opener(NoRedirect)
    request = urllib.request.Request(url, method="GET", headers={"User-Agent": "sovereign-ai-local-load-probe/1.0"})
    started = time.perf_counter()
    try:
        with opener.open(request, timeout=timeout) as response:
            response.read(4096)  # Bound response consumption; never store response bodies.
            status = response.status
        return {"status": status, "latency_ms": (time.perf_counter() - started) * 1000, "error": None}
    except urllib.error.HTTPError as exc:
        return {"status": exc.code, "latency_ms": (time.perf_counter() - started) * 1000, "error": "http_error"}
    except Exception as exc:  # Network failures are summarized, not leaked.
        return {"status": None, "latency_ms": (time.perf_counter() - started) * 1000, "error": type(exc).__name__}


def run_load(config: ProbeConfig) -> dict:
    validate_config(config)
    deadline = time.monotonic() + config.duration_seconds
    results = []
    pending = set()
    submitted = 0
    with ThreadPoolExecutor(max_workers=config.concurrency) as pool:
        while (time.monotonic() < deadline and submitted < config.max_requests) or pending:
            while (time.monotonic() < deadline and submitted < config.max_requests
                   and len(pending) < config.concurrency):
                pending.add(pool.submit(_request, config.url, config.timeout_seconds))
                submitted += 1
            if not pending:
                break
            done, pending = wait(pending, timeout=0.1, return_when=FIRST_COMPLETED)
            for future in done:
                results.append(future.result())

    latencies = [item["latency_ms"] for item in results]
    ordered = sorted(latencies)
    def percentile(p: float) -> float:
        if not ordered:
            return 0.0
        return round(ordered[min(len(ordered) - 1, int((len(ordered) - 1) * p))], 2)

    status_counts = {}
    errors = 0
    for item in results:
        key = str(item["status"]) if item["status"] is not None else "network_error"
        status_counts[key] = status_counts.get(key, 0) + 1
        errors += item["error"] is not None

    return {
        "target": config.url,
        "requests": len(results),
        "concurrency_limit": config.concurrency,
        "duration_limit_seconds": config.duration_seconds,
        "max_requests_limit": config.max_requests,
        "status_counts": status_counts,
        "errors": errors,
        "latency_ms": {
            "min": round(min(latencies), 2) if latencies else 0.0,
            "mean": round(statistics.fmean(latencies), 2) if latencies else 0.0,
            "p50": percentile(0.50),
            "p95": percentile(0.95),
            "max": round(max(latencies), 2) if latencies else 0.0,
        },
        "note": "Synthetic GET probe only; not a capacity certification or production test.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000/health")
    parser.add_argument("--concurrency", type=int, default=5)
    parser.add_argument("--duration", type=int, default=10, help="seconds (maximum 60)")
    parser.add_argument("--max-requests", type=int, default=100, help="maximum total requests (maximum 1000)")
    parser.add_argument("--timeout", type=int, default=3, help="per-request timeout seconds (maximum 5)")
    args = parser.parse_args()
    try:
        result = run_load(ProbeConfig(args.url, args.concurrency, args.duration, args.max_requests, args.timeout))
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))
    return 0 if result["requests"] and result["errors"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
