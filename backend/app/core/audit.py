import json, logging
logger = logging.getLogger("sovereign.audit")
def audit_event(action: str, actor: str, tenant: str, details: dict | None = None):
    # Production: forward to append-only/WORM storage or SIEM; never rely on app logs alone.
    logger.info(json.dumps({"event":"audit","action":action,"actor":actor,"tenant":tenant,"details":details or {}}, sort_keys=True))
