"""Portable verification for tenant-scoped audit export pages."""
import hmac
import re

from app.core.audit_verify import event_digest


def _failure(reason: str, event_id=None) -> dict:
    failure = {"reason": reason}
    if event_id is not None:
        failure["event_id"] = event_id
    return failure


def verify_audit_export(payload: dict) -> dict:
    """Verify a portable page and enforce its declared tenant boundary.

    A page may start at the chain root (chain_anchor=None) or continue from a
    previously verified hash. Legacy unhashed rows are reported as unverifiable;
    they are never silently counted as cryptographically verified.
    """
    if not isinstance(payload, dict):
        return {"valid": False, "status": "invalid_export", "failure": "payload_not_object"}
    events = payload.get("events")
    if not isinstance(events, list):
        return {"valid": False, "status": "invalid_export", "failure": "events_not_list"}

    tenant_id = payload.get("tenant_id")
    if tenant_id is not None and (not isinstance(tenant_id, str) or not tenant_id):
        return {"valid": False, "status": "invalid_export", "failure": "invalid_tenant_id"}

    anchor = payload.get("chain_anchor")
    if anchor is not None and (not isinstance(anchor, str) or not re.fullmatch(r"[a-f0-9]{64}", anchor)):
        return {"valid": False, "status": "invalid_export", "failure": "invalid_chain_anchor"}

    previous = anchor
    started = anchor is not None
    checked = 0
    legacy = 0
    failure = None

    for event in events:
        if not isinstance(event, dict):
            failure = _failure("event_not_object")
            break
        event_id = event.get("id")
        if tenant_id is not None and event.get("tenant_id") != tenant_id:
            failure = _failure("tenant_mismatch", event_id)
            break

        event_hash = event.get("event_hash")
        previous_hash = event.get("previous_hash")
        if event_hash is None:
            if started or previous_hash is not None:
                failure = _failure("unexpected_unhashed_event", event_id)
                break
            legacy += 1
            continue

        if not isinstance(event_hash, str) or not re.fullmatch(r"[a-f0-9]{64}", event_hash):
            failure = _failure("invalid_event_hash", event_id)
            break
        if previous_hash is not None and (
            not isinstance(previous_hash, str) or not re.fullmatch(r"[a-f0-9]{64}", previous_hash)
        ):
            failure = _failure("invalid_previous_hash", event_id)
            break
        if not started:
            if previous_hash is not None:
                failure = _failure("invalid_chain_anchor", event_id)
                break
            started = True
        elif previous_hash != previous:
            failure = _failure("previous_hash_mismatch", event_id)
            break

        try:
            expected = event_digest(event)
        except (KeyError, TypeError, ValueError):
            failure = _failure("malformed_event", event_id)
            break
        if not hmac.compare_digest(event_hash, expected):
            failure = _failure("event_hash_mismatch", event_id)
            break
        previous = event_hash
        checked += 1

    status = "tampered" if failure else ("verified" if checked else ("legacy_only" if legacy else "empty"))
    return {
        "valid": False if failure else (True if checked or not legacy else None),
        "status": status,
        "events_checked": checked,
        "legacy_unhashed_events": legacy,
        "tenant_id": tenant_id,
        "chain_anchor": anchor,
        "last_verified_hash": previous,
        "failure": failure,
    }
