from datetime import datetime, timezone, timedelta

import pytest

from app.services.sanctions_freshness import evaluate_snapshot_freshness


NOW = datetime(2026, 12, 6, 12, tzinfo=timezone.utc)


def test_recent_retrieval_is_fresh():
    result = evaluate_snapshot_freshness("UN_SC_CONSOLIDATED", {
        "metadata": {"retrieval": {"downloaded_at": (NOW - timedelta(hours=2)).isoformat()}}
    }, NOW)
    assert result["status"] == "fresh"
    assert result["stale"] is False
    assert result["age_hours"] == 2


def test_old_retrieval_is_stale():
    result = evaluate_snapshot_freshness("UN_SC_CONSOLIDATED", {
        "metadata": {"retrieval": {"downloaded_at": (NOW - timedelta(hours=73)).isoformat()}}
    }, NOW)
    assert result["status"] == "stale"
    assert result["reason"] == "age_exceeds_review_window"


@pytest.mark.parametrize("snapshot,reason", [
    (None, "no_snapshot"),
    ({"metadata": {}}, "retrieval_timestamp_missing"),
    ({"metadata": {"retrieval": {"downloaded_at": "not-a-date"}}}, "retrieval_timestamp_invalid"),
])
def test_missing_or_invalid_retrieval_time_fails_visible(snapshot, reason):
    result = evaluate_snapshot_freshness("UK_SANCTIONS", snapshot, NOW)
    assert result["stale"] is True
    assert result["reason"] == reason


def test_legacy_fetched_at_is_supported_but_does_not_claim_content_update_time():
    result = evaluate_snapshot_freshness("EU_FINANCIAL", {
        "fetched_at": (NOW - timedelta(hours=24)).isoformat(), "metadata": {}
    }, NOW)
    assert result["status"] == "fresh"
    assert result["age_hours"] == 24
