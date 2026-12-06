"""Periodic, read-only sanctions snapshot freshness monitor.

Writes structured JSON alerts to stdout for the container log collector.
It never changes snapshots or takes transaction/account actions.
"""
import argparse
import json
import logging
import os
import time
from datetime import datetime, timezone

from sqlalchemy import create_engine, text

from app.services.global_sanctions_registry import list_sources
from app.services.sanctions_freshness import evaluate_snapshot_freshness

logger = logging.getLogger("sanctions_freshness_monitor")


def collect_report(db, now=None):
    rows = db.execute(text("""
        SELECT DISTINCT ON (source_id)
               source_id,status,source_updated_at,fetched_at,payload_sha256,
               record_count,parser_version,metadata
        FROM sanctions_source_snapshots
        ORDER BY source_id,fetched_at DESC
    """)).mappings().all()
    snapshots = {row["source_id"]: dict(row) for row in rows}
    items = []
    for source in list_sources():
        source_id = source["source_id"]
        snapshot = snapshots.get(source_id)
        freshness = evaluate_snapshot_freshness(source_id, snapshot, now)
        if snapshot and snapshot["status"] != "active":
            freshness = {**freshness, "status": "inactive_snapshot", "stale": True,
                         "reason": "latest_snapshot_not_active"}
        item = {
            "source_id": source_id,
            "ingestion_status": source["ingestion_status"],
            "snapshot_status": snapshot["status"] if snapshot else None,
            "record_count": snapshot["record_count"] if snapshot else 0,
            "payload_sha256": snapshot["payload_sha256"] if snapshot else None,
            "source_updated_at": snapshot["source_updated_at"].isoformat()
                if snapshot and snapshot["source_updated_at"] else None,
            "freshness": freshness,
        }
        items.append(item)
    alerts = [
        {"severity": "warning", "source_id": item["source_id"],
         "reason": item["freshness"]["reason"], "freshness": item["freshness"]}
        for item in items if item["freshness"]["stale"]
    ]
    return {
        "observed_at": (now or datetime.now(timezone.utc)).isoformat(),
        "source_count": len(items),
        "stale_source_count": len(alerts),
        "alerts": alerts,
        "sources": items,
        "notice": "Operational age warnings only; not publisher freshness or legal validity.",
    }


def run_once(engine):
    with engine.connect() as db:
        report = collect_report(db)
    logger.info(json.dumps(report, sort_keys=True, default=str))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="Run one check and exit")
    parser.add_argument("--interval-seconds", type=int,
                        default=int(os.getenv("SANCTIONS_FRESHNESS_INTERVAL_SECONDS", "21600")))
    args = parser.parse_args()
    if not 60 <= args.interval_seconds <= 604800:
        parser.error("--interval-seconds must be between 60 and 604800")
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise SystemExit("DATABASE_URL is required")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    engine = create_engine(database_url, pool_pre_ping=True)
    try:
        while True:
            try:
                run_once(engine)
            except Exception:
                logger.exception("sanctions_freshness_monitor_failed")
                if args.once:
                    raise
            if args.once:
                break
            time.sleep(args.interval_seconds)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
