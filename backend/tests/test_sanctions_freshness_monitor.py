from datetime import datetime, timezone, timedelta

from app.scripts.sanctions_freshness_monitor import collect_report


class FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def mappings(self):
        return self

    def all(self):
        return self._rows


class FakeDB:
    def __init__(self, rows):
        self.rows = rows

    def execute(self, statement):
        return FakeResult(self.rows)


def test_monitor_reports_unimported_and_stale_sources():
    now = datetime(2026, 12, 6, 12, tzinfo=timezone.utc)
    rows = [{
        "source_id": "UN_SC_CONSOLIDATED",
        "status": "active",
        "source_updated_at": None,
        "fetched_at": now - timedelta(hours=100),
        "payload_sha256": "a" * 64,
        "record_count": 10,
        "parser_version": "test",
        "metadata": {"retrieval": {"downloaded_at": (now - timedelta(hours=100)).isoformat()}},
    }]
    report = collect_report(FakeDB(rows), now)
    assert report["source_count"] >= 8
    assert report["stale_source_count"] >= 2
    un_imported = next(x for x in report["sources"] if x["source_id"] == "BD_BFIU_DESIGNATIONS")
    assert un_imported["freshness"]["reason"] == "no_snapshot"
    stale = next(x for x in report["alerts"] if x["source_id"] == "UN_SC_CONSOLIDATED")
    assert stale["reason"] == "age_exceeds_review_window"


def test_monitor_flags_latest_non_active_snapshot():
    now = datetime(2026, 12, 6, 12, tzinfo=timezone.utc)
    rows = [{
        "source_id": "UK_SANCTIONS",
        "status": "loading",
        "source_updated_at": None,
        "fetched_at": now - timedelta(hours=1),
        "payload_sha256": "b" * 64,
        "record_count": 0,
        "parser_version": "test",
        "metadata": {"retrieval": {"downloaded_at": now.isoformat()}},
    }]
    report = collect_report(FakeDB(rows), now)
    item = next(x for x in report["sources"] if x["source_id"] == "UK_SANCTIONS")
    assert item["freshness"]["status"] == "inactive_snapshot"
    assert item["freshness"]["reason"] == "latest_snapshot_not_active"
