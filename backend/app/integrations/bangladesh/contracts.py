"""Provider-neutral contract boundary. No HTTP client or live endpoint is enabled here."""
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
from typing import Any, Mapping, Protocol
from urllib.parse import urlparse

class Capability(str, Enum):
    ACCOUNT_LOOKUP = "account_lookup"
    BALANCE_READ = "balance_read"
    PAYMENT_INITIATE = "payment_initiate"
    PAYMENT_STATUS = "payment_status"
    STATEMENT_EXPORT = "statement_export"
    REFUND = "refund"

@dataclass(frozen=True)
class ProviderContract:
    provider_code: str
    contract_version: str
    sandbox_base_url: str
    credential_ref: str
    capabilities: tuple[Capability, ...]
    idempotency_header: str
    webhook_signature_header: str
    max_clock_skew_seconds: int = 300

    def validate(self) -> None:
        if not self.provider_code or not self.contract_version:
            raise ValueError("provider_code and contract_version are required")
        parsed = urlparse(self.sandbox_base_url)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("sandbox URL must be HTTPS and contain no embedded credentials")
        if not self.credential_ref.startswith(("secret://", "vault://", "kms://")):
            raise ValueError("credential_ref must be a secret-manager reference, never a secret value")
        if not self.idempotency_header or not self.webhook_signature_header:
            raise ValueError("idempotency and webhook signature headers are required")
        if self.max_clock_skew_seconds < 1 or self.max_clock_skew_seconds > 900:
            raise ValueError("clock skew must be between 1 and 900 seconds")

class ProviderAdapter(Protocol):
    """Implement this interface only from an approved provider specification."""
    def contract(self) -> ProviderContract: ...
    def health(self) -> Mapping[str, Any]: ...
    def payment_status(self, provider_reference: str) -> Mapping[str, Any]: ...
    def statement_page(self, cursor: str | None = None) -> Mapping[str, Any]: ...

class LiveAccessDenied(RuntimeError):
    pass

def assert_live_access_approved(*, institution_code: str, agreement_id: str | None,
                                sandbox_uat_evidence: str | None,
                                security_approval_id: str | None,
                                production_approval_id: str | None) -> None:
    """Fail closed until all institution-specific evidence references are supplied."""
    evidence = (institution_code, agreement_id, sandbox_uat_evidence,
                security_approval_id, production_approval_id)
    if not all(isinstance(item, str) and item.strip() for item in evidence):
        raise LiveAccessDenied("Live connector blocked: institution, agreement, UAT, security and production approvals required")

def validate_payment_request(payload: Mapping[str, Any]) -> dict[str, str]:
    """Validate a safe payment command envelope; does not transmit or execute it."""
    required = ("idempotency_key", "amount", "currency", "beneficiary_ref", "maker_user_id")
    missing = [key for key in required if not str(payload.get(key, "")).strip()]
    if missing:
        raise ValueError("Missing required payment fields: " + ", ".join(missing))
    from decimal import Decimal, InvalidOperation
    try:
        amount = Decimal(str(payload["amount"]))
    except (InvalidOperation, ValueError):
        raise ValueError("amount must be a decimal string") from None
    if not amount.is_finite() or amount <= 0:
        raise ValueError("amount must be finite and positive")
    currency = str(payload["currency"]).upper()
    if len(currency) != 3 or not currency.isalpha():
        raise ValueError("currency must be a 3-letter code")
    if len(str(payload["idempotency_key"])) < 16:
        raise ValueError("idempotency_key must contain at least 16 characters")
    if not str(payload["beneficiary_ref"]).strip():
        raise ValueError("beneficiary_ref is required")
    return {
        "idempotency_key": str(payload["idempotency_key"]),
        "amount": format(amount, "f"),
        "currency": currency,
        "beneficiary_ref": str(payload["beneficiary_ref"]),
        "maker_user_id": str(payload["maker_user_id"]),
    }
