"""Provider-neutral contract boundary. No HTTP client or live endpoint is enabled here."""
from __future__ import annotations

import re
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


_HEADER_TOKEN = re.compile(r"^[!#$%&'*+.^_`|~0-9A-Za-z-]+$")
_PROVIDER_CODE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,63}$")
_CONTRACT_VERSION = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$")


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
        if not isinstance(self.provider_code, str) or not _PROVIDER_CODE.fullmatch(self.provider_code):
            raise ValueError("provider_code must be a lowercase identifier (2-64 safe characters)")
        if not isinstance(self.contract_version, str) or not _CONTRACT_VERSION.fullmatch(self.contract_version):
            raise ValueError("contract_version must be a 1-64 character version identifier")

        if not isinstance(self.sandbox_base_url, str) or not self.sandbox_base_url:
            raise ValueError("sandbox URL is required")
        try:
            parsed = urlparse(self.sandbox_base_url)
            port = parsed.port
        except ValueError:
            raise ValueError("sandbox URL is malformed") from None
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
                or parsed.query or parsed.fragment or port == 0
                or any(ord(char) < 33 for char in self.sandbox_base_url)):
            raise ValueError("sandbox URL must be a clean HTTPS URL without credentials, query or fragment")

        if not isinstance(self.credential_ref, str):
            raise ValueError("credential_ref must be a secret-manager reference")
        try:
            secret = urlparse(self.credential_ref)
        except ValueError:
            raise ValueError("credential_ref is malformed") from None
        if (secret.scheme not in {"secret", "vault", "kms"} or not secret.netloc
                or not secret.path.strip("/") or secret.username or secret.password
                or secret.query or secret.fragment
                or any(ord(char) < 33 for char in self.credential_ref)):
            raise ValueError("credential_ref must be a non-empty secret-manager URI, never a secret value")

        if (not isinstance(self.capabilities, tuple) or not self.capabilities
                or any(not isinstance(item, Capability) for item in self.capabilities)
                or len(set(self.capabilities)) != len(self.capabilities)):
            raise ValueError("capabilities must be a non-empty tuple of unique Capability values")

        for label, header in (("idempotency", self.idempotency_header),
                              ("webhook signature", self.webhook_signature_header)):
            if not isinstance(header, str) or not _HEADER_TOKEN.fullmatch(header):
                raise ValueError(f"{label} header must be a valid HTTP field name")
        if self.idempotency_header.lower() == self.webhook_signature_header.lower():
            raise ValueError("idempotency and webhook signature headers must be different")
        if (isinstance(self.max_clock_skew_seconds, bool)
                or not isinstance(self.max_clock_skew_seconds, int)
                or not 1 <= self.max_clock_skew_seconds <= 900):
            raise ValueError("clock skew must be an integer between 1 and 900 seconds")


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
    if not isinstance(payload, Mapping):
        raise ValueError("payment request must be an object")
    required = ("idempotency_key", "amount", "currency", "beneficiary_ref", "maker_user_id")
    missing = [key for key in required if not isinstance(payload.get(key), str)
               or not payload.get(key).strip()]
    if missing:
        raise ValueError("Missing required string payment fields: " + ", ".join(missing))

    from decimal import Decimal, InvalidOperation
    try:
        amount = Decimal(payload["amount"])
    except (InvalidOperation, ValueError):
        raise ValueError("amount must be a decimal string") from None
    if not amount.is_finite() or amount <= 0:
        raise ValueError("amount must be finite and positive")

    currency = payload["currency"].upper()
    if not re.fullmatch(r"[A-Z]{3}", currency, flags=re.ASCII):
        raise ValueError("currency must be a 3-letter ASCII code")
    idempotency_key = payload["idempotency_key"]
    if not 16 <= len(idempotency_key) <= 128 or any(ord(c) < 33 or ord(c) > 126 for c in idempotency_key):
        raise ValueError("idempotency_key must be 16-128 printable ASCII characters")
    if len(payload["beneficiary_ref"]) > 256 or len(payload["maker_user_id"]) > 128:
        raise ValueError("beneficiary_ref or maker_user_id exceeds the allowed length")
    return {
        "idempotency_key": idempotency_key,
        "amount": format(amount, "f"),
        "currency": currency,
        "beneficiary_ref": payload["beneficiary_ref"],
        "maker_user_id": payload["maker_user_id"],
    }
