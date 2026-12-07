"""Small fail-closed PII redaction and append-only lineage primitives."""
from __future__ import annotations
from dataclasses import dataclass
import hashlib
import json
import re

# Deliberately conservative utility patterns. This is not a substitute for a
# trained DLP classifier, document-level inspection, or human review.
_BD_DIGITS = "0-9০-৯"
_PATTERNS = (
    # PEM blocks must be matched before single-line patterns; DOTALL is intentional.
    (re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----.*?-----END (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----", re.DOTALL), "[REDACTED_PRIVATE_KEY]"),
    (re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"), "[REDACTED_AWS_ACCESS_KEY_ID]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"), "[REDACTED_SLACK_TOKEN]"),
    (re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b"), "[REDACTED_GOOGLE_API_KEY]"),
    (re.compile(r"(?i)\b(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{12,}\b"), "[REDACTED_PAYMENT_SECRET]"),
    (re.compile(r"(?i)\b(?:access[_ -]?token|refresh[_ -]?token|client[_ -]?secret|password|api[_ -]?key|private[_ -]?key)\s*[:=]\s*[^\s,;]+"), "[REDACTED_SECRET]"),
    # Three-part compact JWTs can appear outside an Authorization: Bearer header.
    # Require a JWT-like base64url header prefix and non-trivial payload/signature.
    (re.compile(r"\beyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"), "[REDACTED_JWT]"),
    (re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{8,}"), "[REDACTED_BEARER_TOKEN]"),
    (re.compile(rf"(?<![{_BD_DIGITS}])(?:\+?(?:880|৮৮০)[ .-]?)?(?:0|০)?[1১][3-9৩-৯](?:[ .-]?[{_BD_DIGITS}]){{8}}(?![{_BD_DIGITS}])"), "[REDACTED_PHONE]"),
    # Contextual national identity, account, passport, IBAN and payment-card values.
    # Context labels reduce false positives on ordinary numeric references.
    (re.compile(r"(?i)(?:\\bNID\\b\\s*(?:number|no\\.?|নম্বর)?|\\bnational[\\s-]*id(?:entity)?(?:\\s*(?:number|no\\.?))?|জাতীয় পরিচয়(?:পত্র|\\s*নম্বর)?)\\s*[:=#-]?\\s*[0-9০-৯]{10,17}"), "[REDACTED_NATIONAL_ID]"),
    (re.compile(r"(?i)(?:\\baccount|\\bacct\\.?|অ্যাকাউন্ট)\\s*(?:number|no\\.?|#|নম্বর|নং)\\s*[:=#-]?\\s*[0-9০-৯][0-9০-৯ -]{6,24}[0-9০-৯]"), "[REDACTED_ACCOUNT_NUMBER]"),
    (re.compile(r"(?i)\\bpassport\\s*(?:number|no\\.?|#)?\\s*[:=#-]?\\s*[A-Z0-9]{6,12}\\b"), "[REDACTED_PASSPORT]"),
    (re.compile(r"(?i)\\bIBAN\\s*[:=#-]?\\s*[A-Z]{2}[0-9]{2}[A-Z0-9]{11,30}\\b"), "[REDACTED_IBAN]"),
    (re.compile(r"(?i)(?:\\b(?:credit\\s+card|debit\\s+card|card)|কার্ড)\\s*(?:number|no\\.?|#|নম্বর|নং)?\\s*[:=#-]?\\s*(?:[0-9০-৯][ -]?){12,18}[0-9০-৯]"), "[REDACTED_PAYMENT_CARD]"),
    (re.compile(rf"(?<![{_BD_DIGITS}])[{_BD_DIGITS}]{{13,17}}(?![{_BD_DIGITS}])"), "[REDACTED_IDENTIFIER]"),
    (re.compile(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b"), "[REDACTED_EMAIL]"),
)


def redact_unstructured_text(value: str) -> str:
    """Redact common secrets and identifiers in English/Bangla text.

    Returns a transformed string; callers must not interpret this as proof that
    all personal or confidential data has been detected.
    """
    if not isinstance(value, str):
        raise TypeError("value must be text")
    output = value
    for pattern, replacement in _PATTERNS:
        output = pattern.sub(replacement, output)
    return output


@dataclass(frozen=True)
class LineageEvent:
    tenant_id: str
    dataset_id: str
    action: str
    source_ref: str
    actor_id: str
    previous_hash: str
    event_hash: str


class LineageChain:
    """In-memory reference implementation; production requires durable WORM-backed storage."""
    def __init__(self):
        self._events: list[LineageEvent] = []

    def append(self, *, tenant_id: str, dataset_id: str, action: str, source_ref: str, actor_id: str) -> LineageEvent:
        if not all((tenant_id, dataset_id, action, source_ref, actor_id)):
            raise ValueError("tenant, dataset, action, source and actor are required")
        previous = self._events[-1].event_hash if self._events else "0" * 64
        body = {"tenant_id": tenant_id, "dataset_id": dataset_id, "action": action,
                "source_ref": source_ref, "actor_id": actor_id, "previous_hash": previous}
        digest = hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        event = LineageEvent(tenant_id, dataset_id, action, source_ref, actor_id, previous, digest)
        self._events.append(event)
        return event

    def verify(self) -> bool:
        previous = "0" * 64
        for event in self._events:
            body = {"tenant_id": event.tenant_id, "dataset_id": event.dataset_id, "action": event.action,
                    "source_ref": event.source_ref, "actor_id": event.actor_id, "previous_hash": previous}
            digest = hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            if event.previous_hash != previous or event.event_hash != digest:
                return False
            previous = event.event_hash
        return True

    @property
    def events(self) -> tuple[LineageEvent, ...]:
        return tuple(self._events)
