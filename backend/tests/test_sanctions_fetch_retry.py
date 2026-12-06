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


def test_fetch_persists_retry_and_success_attempt_history(tmp_path):
    import json

    ledger = tmp_path / "private" / "attempts.jsonl"
    calls = []

    def fetcher(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise _http_status_error(503)
        return {"source_id": "UN_SC_CONSOLIDATED", "payload_sha256": "a" * 64,
                "entry_count": 12}

    result = fetch_with_retry("UN_SC_CONSOLIDATED", str(tmp_path / "snapshot.json"),
                              sleep=lambda _: None, fetcher=fetcher,
                              attempt_log=str(ledger))
    records = [json.loads(line) for line in ledger.read_text().splitlines()]
    assert result["entry_count"] == 12
    assert [item["outcome"] for item in records] == ["retrying", "succeeded"]
    assert records[0]["http_status"] == 503
    assert records[0]["retry_delay_seconds"] == 2
    assert records[1]["payload_sha256"] == "a" * 64
    assert records[1]["entry_count"] == 12
    assert ledger.stat().st_mode & 0o777 == 0o600
    assert all("exception" not in item and "url" not in item for item in records)


def test_fetch_persists_permanent_failure_without_retry(tmp_path):
    import json

    ledger = tmp_path / "attempts.jsonl"

    def fetcher(*args, **kwargs):
        raise _http_status_error(403)

    with pytest.raises(httpx.HTTPStatusError):
        fetch_with_retry("UK_SANCTIONS", str(tmp_path / "snapshot.json"),
                         fetcher=fetcher, sleep=lambda _: None,
                         attempt_log=str(ledger))
    record = json.loads(ledger.read_text())
    assert record["outcome"] == "failed"
    assert record["error_category"] == "http_status"
    assert record["http_status"] == 403
    assert record["retry_delay_seconds"] is None


def test_attempt_ledger_rejects_symlink(tmp_path):
    from app.scripts.fetch_official_sanctions_source import _append_attempt_record

    target = tmp_path / "real.jsonl"
    target.write_text("")
    link = tmp_path / "linked.jsonl"
    link.symlink_to(target)
    with pytest.raises(ValueError, match="attempt_log_must_not_be_symlink"):
        _append_attempt_record(str(link), {"source_id": "UN_SC_CONSOLIDATED"})
    assert target.read_text() == ""
