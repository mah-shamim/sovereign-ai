"""Portable verification for tenant-scoped audit export pages."""
import hmac
from app.core.audit_verify import event_digest


def verify_audit_export(payload: dict) -> dict:
    events = payload.get("events")
    if not isinstance(events, list):
        return {"valid": False, "status": "invalid_export", "failure": "events_not_list"}
    anchor = payload.get("chain_anchor")
    previous = anchor
    started = anchor is not None
    checked = 0
    legacy = 0
    failure = None
    for event in events:
        event_hash = event.get("event_hash")
        previous_hash = event.get("previous_hash")
        if event_hash is None:
            if started or previous_hash is not None:
                failure = {"event_id": event.get("id"), "reason": "unexpected_unhashed_event"}
                break
            legacy += 1
            continue
        if not started:
            if previous_hash is not None:
                failure = {"event_id": event.get("id"), "reason": "invalid_chain_anchor"}
                break
            started = True
        elif previous_hash != previous:
            failure = {"event_id": event.get("id"), "reason": "previous_hash_mismatch"}
            break
        expected = event_digest(event)
        if not hmac.compare_digest(str(event_hash), expected):
            failure = {"event_id": event.get("id"), "reason": "event_hash_mismatch"}
            break
        previous = event_hash
        checked += 1
    status = "tampered" if failure else ("verified" if checked else ("legacy_only" if legacy else "empty"))
    return {
        "valid": False if failure else (True if checked or not legacy else None),
        "status": status,
        "events_checked": checked,
        "legacy_unhashed_events": legacy,
        "chain_anchor": anchor,
        "last_verified_hash": previous,
        "failure": failure,
    }
