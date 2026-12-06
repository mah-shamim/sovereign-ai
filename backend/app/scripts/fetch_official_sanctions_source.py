"""Fetch and normalize one supported official sanctions source to a snapshot JSON."""
import argparse
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

from app.services.official_sanctions_adapters import fetch_official_snapshot

RETRYABLE_HTTP_STATUS = {429, 500, 502, 503, 504}


def _error_category(exc):
    if isinstance(exc, httpx.TimeoutException):
        return "network_timeout", None
    if isinstance(exc, httpx.TransportError):
        return "network_transport", None
    if isinstance(exc, httpx.HTTPStatusError):
        return "http_status", exc.response.status_code
    return "validation_or_unclassified", None


def _is_retryable_fetch_error(exc):
    if isinstance(exc, (httpx.TimeoutException, httpx.TransportError)):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in RETRYABLE_HTTP_STATUS
    return False


def _append_attempt_record(path, record):
    """Append a PII-free JSONL attempt record with restrictive permissions and fsync."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink():
        raise ValueError("attempt_log_must_not_be_symlink")
    flags = os.O_APPEND | os.O_CREAT | os.O_WRONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = os.open(str(target), flags, 0o600)
    try:
        os.fchmod(fd, 0o600)
        payload = (json.dumps(record, sort_keys=True, separators=(",", ":")) + "\\n").encode("utf-8")
        os.write(fd, payload)
        os.fsync(fd)
    finally:
        os.close(fd)


def _record_attempt(path, source_id, attempt, outcome, category, status_code=None,
                    delay_seconds=None, result=None):
    if not path:
        return
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source_id": source_id,
        "attempt": attempt,
        "outcome": outcome,
        "error_category": category,
        "http_status": status_code,
        "retry_delay_seconds": delay_seconds,
    }
    if isinstance(result, dict):
        record["payload_sha256"] = result.get("payload_sha256")
        record["entry_count"] = result.get("entry_count")
    _append_attempt_record(path, record)


def fetch_with_retry(source_id, output_path, eu_xsd_path=None, eu_xsd_sha256=None,
                     max_attempts=3, base_delay_seconds=2, max_delay_seconds=30,
                     sleep=time.sleep, fetcher=fetch_official_snapshot, attempt_log=None):
    """Retry transient HTTP/network errors; optionally persist PII-free attempt history."""
    if not 1 <= max_attempts <= 5:
        raise ValueError("max_attempts_must_be_between_1_and_5")
    if not 1 <= base_delay_seconds <= 60:
        raise ValueError("base_delay_seconds_must_be_between_1_and_60")
    if not base_delay_seconds <= max_delay_seconds <= 300:
        raise ValueError("max_delay_seconds_must_be_between_base_and_300")
    for attempt in range(1, max_attempts + 1):
        try:
            result = fetcher(source_id, output_path, eu_xsd_path=eu_xsd_path,
                             eu_xsd_sha256=eu_xsd_sha256)
            _record_attempt(attempt_log, source_id, attempt, "succeeded", None,
                            result=result)
            return result
        except Exception as exc:
            category, status_code = _error_category(exc)
            retryable = _is_retryable_fetch_error(exc) and attempt < max_attempts
            delay = min(base_delay_seconds * (2 ** (attempt - 1)), max_delay_seconds) if retryable else None
            _record_attempt(attempt_log, source_id, attempt,
                            "retrying" if retryable else "failed", category,
                            status_code=status_code, delay_seconds=delay)
            if not retryable:
                raise
            sleep(delay)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, choices=["UN_SC_CONSOLIDATED", "UK_SANCTIONS", "OFAC_SDN", "CA_AUTONOMOUS", "AU_CONSOLIDATED", "EU_FINANCIAL"])
    parser.add_argument("--output", required=True)
    parser.add_argument("--attempt-log", default=os.getenv("SANCTIONS_FETCH_ATTEMPT_LOG"),
                        help="Optional append-only JSONL attempt ledger path; store on a persistent private volume")
    parser.add_argument("--eu-xsd", help="Local official EU FSF v1.1 XSD file downloaded through the Commission FSF portal")
    parser.add_argument("--eu-xsd-sha256", help="Expected SHA-256 pin for the local EU XSD")
    parser.add_argument("--max-attempts", type=int, default=int(os.getenv("SANCTIONS_FETCH_MAX_ATTEMPTS", "3")))
    parser.add_argument("--base-delay-seconds", type=int, default=int(os.getenv("SANCTIONS_FETCH_BASE_DELAY_SECONDS", "2")))
    parser.add_argument("--max-delay-seconds", type=int, default=int(os.getenv("SANCTIONS_FETCH_MAX_DELAY_SECONDS", "30")))
    args = parser.parse_args()
    print(json.dumps(fetch_with_retry(
        args.source, args.output, eu_xsd_path=args.eu_xsd,
        eu_xsd_sha256=args.eu_xsd_sha256, max_attempts=args.max_attempts,
        base_delay_seconds=args.base_delay_seconds,
        max_delay_seconds=args.max_delay_seconds, attempt_log=args.attempt_log
    ), indent=2))


if __name__ == "__main__":
    main()
