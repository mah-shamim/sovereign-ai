"""Operational freshness evaluation for imported sanctions snapshots.

Freshness is an operator warning, not a legal validity determination.
"""
from datetime import datetime, timezone

# Conservative operational review windows, not claims about publisher SLAs.
MAX_AGE_HOURS = {
    "UN_SC_CONSOLIDATED": 72,
    "OFAC_SDN": 72,
    "OFAC_NON_SDN_ENHANCED": 72,
    "UK_SANCTIONS": 72,
    "EU_FINANCIAL": 168,
    "CA_AUTONOMOUS": 168,
    "AU_CONSOLIDATED": 168,
}


def evaluate_snapshot_freshness(source_id: str, snapshot: dict | None,
                                now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    limit = MAX_AGE_HOURS.get(source_id, 168)
    if not snapshot:
        return {"status": "never_imported", "age_hours": None,
                "max_age_hours": limit, "stale": True, "reason": "no_snapshot"}
    metadata = snapshot.get("metadata") or {}
    retrieval = metadata.get("retrieval") if isinstance(metadata, dict) else {}
    retrieval = retrieval if isinstance(retrieval, dict) else {}
    raw_time = retrieval.get("downloaded_at") or snapshot.get("fetched_at")
    if not raw_time:
        return {"status": "unknown", "age_hours": None,
                "max_age_hours": limit, "stale": True,
                "reason": "retrieval_timestamp_missing"}
    try:
        retrieved = datetime.fromisoformat(str(raw_time).replace("Z", "+00:00"))
        if retrieved.tzinfo is None:
            retrieved = retrieved.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return {"status": "unknown", "age_hours": None,
                "max_age_hours": limit, "stale": True,
                "reason": "retrieval_timestamp_invalid"}
    age = max(0.0, (now - retrieved.astimezone(timezone.utc)).total_seconds() / 3600)
    stale = age > limit
    return {"status": "stale" if stale else "fresh",
            "age_hours": round(age, 2), "max_age_hours": limit,
            "stale": stale, "reason": "age_exceeds_review_window" if stale else "within_review_window"}
