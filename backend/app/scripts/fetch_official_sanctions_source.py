"""Fetch and normalize one supported official sanctions source to a snapshot JSON."""
import argparse
import json
import os
import time

import httpx

from app.services.official_sanctions_adapters import (
    OfficialSanctionsSourceError,
    fetch_official_snapshot,
)

RETRYABLE_HTTP_STATUS = {429, 500, 502, 503, 504}


def _is_retryable_fetch_error(exc):
    if isinstance(exc, (httpx.TimeoutException, httpx.TransportError)):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in RETRYABLE_HTTP_STATUS
    return False


def fetch_with_retry(source_id, output_path, eu_xsd_path=None, eu_xsd_sha256=None,
                     max_attempts=3, base_delay_seconds=2, max_delay_seconds=30,
                     sleep=time.sleep, fetcher=fetch_official_snapshot):
    """Retry only transient HTTP/network failures; never retry parser/validation errors."""
    if not 1 <= max_attempts <= 5:
        raise ValueError("max_attempts_must_be_between_1_and_5")
    if not 1 <= base_delay_seconds <= 60:
        raise ValueError("base_delay_seconds_must_be_between_1_and_60")
    if not base_delay_seconds <= max_delay_seconds <= 300:
        raise ValueError("max_delay_seconds_must_be_between_base_and_300")
    for attempt in range(1, max_attempts + 1):
        try:
            return fetcher(source_id, output_path, eu_xsd_path=eu_xsd_path,
                           eu_xsd_sha256=eu_xsd_sha256)
        except Exception as exc:
            if not _is_retryable_fetch_error(exc) or attempt >= max_attempts:
                raise
            delay = min(base_delay_seconds * (2 ** (attempt - 1)), max_delay_seconds)
            sleep(delay)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, choices=["UN_SC_CONSOLIDATED", "UK_SANCTIONS", "OFAC_SDN", "CA_AUTONOMOUS", "AU_CONSOLIDATED", "EU_FINANCIAL"])
    parser.add_argument("--output", required=True)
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
        max_delay_seconds=args.max_delay_seconds
    ), indent=2))


if __name__ == "__main__":
    main()
