"""Read-only verification for tenant-scoped append-only audit hash chains."""
import hashlib
import hmac
import json


def event_digest(row) -> str:
    """Recompute the exact digest format used by app.core.audit.audit_event."""
    occurred = row["created_at"]
    if hasattr(occurred, "isoformat"):
        occurred = occurred.isoformat()
    details = row["details"]
    payload = json.dumps(details or {}, sort_keys=True, separators=(",", ":"), default=str)
    material = "|".join([
        str(row["previous_hash"] or ""),
        str(row["tenant_id"]),
        str(row["actor"]),
        str(row["action"]),
        str(occurred),
        payload,
        str(row["request_id"] or ""),
    ])
    return hashlib.sha256(material.encode()).hexdigest()


def verify_audit_rows(rows) -> dict:
    """Verify an ordered tenant chain; report legacy unhashed rows separately.

    Old records created before hash chaining are an explicitly reported legacy
    prefix. Verification begins at the first hashed record, which must anchor
    to a NULL previous_hash. Any later gap, mismatch, or malformed record fails.
    """
    previous = None
    started = False
    legacy_count = 0
    checked = 0
    first_verified_id = None
    failure = None

    for row in rows:
        event_hash = row["event_hash"]
        previous_hash = row["previous_hash"]
        if event_hash is None:
            if started or previous_hash is not None:
                failure = {"event_id": row["id"], "reason": "unexpected_unhashed_event"}
                break
            legacy_count += 1
            continue

        if not started:
            if previous_hash is not None:
                failure = {"event_id": row["id"], "reason": "invalid_chain_anchor"}
                break
            started = True
            first_verified_id = row["id"]
        elif previous_hash != previous:
            failure = {"event_id": row["id"], "reason": "previous_hash_mismatch"}
            break

        expected = event_digest(row)
        if not hmac.compare_digest(str(event_hash), expected):
            failure = {"event_id": row["id"], "reason": "event_hash_mismatch"}
            break
        previous = event_hash
        checked += 1

    status = "tampered" if failure else ("verified" if checked else ("legacy_only" if legacy_count else "empty"))
    return {
        "valid": False if failure else (True if checked or not legacy_count else None),
        "status": status,
        "events_checked": checked,
        "legacy_unhashed_events": legacy_count,
        "first_verified_event_id": first_verified_id,
        "last_verified_hash": previous,
        "failure": failure,
    }
