import httpx
import pytest

from app.scripts.fetch_official_sanctions_source import fetch_with_retry
from app.services.official_sanctions_adapters import OfficialSanctionsSourceError


def _http_status_error(status):
    request = httpx.Request("GET", "https://example.test/feed")
    response = httpx.Response(status, request=request)
    return httpx.HTTPStatusError("publisher response", request=request, response=response)


def test_fetch_retries_transient_http_errors_with_capped_exponential_backoff():
    calls = []
    delays = []

    def fetcher(*args, **kwargs):
        calls.append(1)
        if len(calls) < 3:
            raise _http_status_error(503)
        return {"source_id": "UN_SC_CONSOLIDATED"}

    result = fetch_with_retry("UN_SC_CONSOLIDATED", "/tmp/snapshot.json",
                              max_attempts=4, base_delay_seconds=2,
                              max_delay_seconds=3, sleep=delays.append,
                              fetcher=fetcher)

    assert result["source_id"] == "UN_SC_CONSOLIDATED"
    assert len(calls) == 3
    assert delays == [2, 3]


def test_fetch_does_not_retry_permanent_http_errors():
    calls = []

    def fetcher(*args, **kwargs):
        calls.append(1)
        raise _http_status_error(403)

    with pytest.raises(httpx.HTTPStatusError):
        fetch_with_retry("UN_SC_CONSOLIDATED", "/tmp/snapshot.json",
                         sleep=lambda _: pytest.fail("must not sleep"),
                         fetcher=fetcher)
    assert len(calls) == 1


def test_fetch_does_not_retry_parser_or_validation_errors():
    calls = []

    def fetcher(*args, **kwargs):
        calls.append(1)
        raise OfficialSanctionsSourceError("unexpected_xml_root")

    with pytest.raises(OfficialSanctionsSourceError, match="unexpected_xml_root"):
        fetch_with_retry("UN_SC_CONSOLIDATED", "/tmp/snapshot.json",
                         sleep=lambda _: pytest.fail("must not sleep"),
                         fetcher=fetcher)
    assert len(calls) == 1


def test_fetch_retries_network_timeout_then_succeeds():
    calls = []

    def fetcher(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise httpx.ConnectTimeout("temporary timeout")
        return {"ok": True}

    result = fetch_with_retry("UN_SC_CONSOLIDATED", "/tmp/snapshot.json",
                              sleep=lambda _: None, fetcher=fetcher)
    assert result == {"ok": True}
    assert len(calls) == 2


@pytest.mark.parametrize("kwargs", [
    {"max_attempts": 0},
    {"max_attempts": 6},
    {"base_delay_seconds": 0},
    {"max_delay_seconds": 301},
    {"base_delay_seconds": 5, "max_delay_seconds": 4},
])
def test_fetch_retry_policy_rejects_unsafe_bounds(kwargs):
    with pytest.raises(ValueError):
        fetch_with_retry("UN_SC_CONSOLIDATED", "/tmp/snapshot.json", **kwargs)
