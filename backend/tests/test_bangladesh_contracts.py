import unittest
from app.integrations.bangladesh.contracts import (
    ProviderContract, Capability, LiveAccessDenied, assert_live_access_approved,
    validate_payment_request,
)


class BangladeshProviderContractTests(unittest.TestCase):
    def contract(self, **overrides):
        values = dict(provider_code="bkash", contract_version="sandbox-v1",
            sandbox_base_url="https://sandbox.example.invalid/api",
            credential_ref="secret://sovereign-demo/bkash/sandbox",
            capabilities=(Capability.PAYMENT_STATUS, Capability.STATEMENT_EXPORT),
            idempotency_header="Idempotency-Key", webhook_signature_header="X-Signature")
        values.update(overrides)
        return ProviderContract(**values)

    def test_valid_contract_uses_secret_reference(self):
        self.contract().validate()

    def test_rejects_http_or_embedded_credentials(self):
        for url in ("http://sandbox.example.invalid", "https://user:pass@sandbox.example.invalid"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                self.contract(sandbox_base_url=url).validate()

    def test_rejects_query_fragment_and_malformed_url(self):
        for url in ("https://sandbox.example.invalid/api?token=leak",
                    "https://sandbox.example.invalid/api#fragment",
                    "https://sandbox.example.invalid:bad/api"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                self.contract(sandbox_base_url=url).validate()

    def test_rejects_raw_or_incomplete_secret_reference(self):
        for ref in ("super-secret-token", "secret://", "vault:///missing-name",
                    "kms://key/alias?password=oops"):
            with self.subTest(ref=ref), self.assertRaises(ValueError):
                self.contract(credential_ref=ref).validate()

    def test_rejects_invalid_header_names_and_duplicate_headers(self):
        for values in ({"idempotency_header": "Bad Header"},
                       {"webhook_signature_header": "X-Signature\r\nInjected: yes"},
                       {"idempotency_header": "X-Signature"}):
            with self.subTest(values=values), self.assertRaises(ValueError):
                self.contract(**values).validate()

    def test_rejects_invalid_capabilities_and_clock_skew(self):
        for values in ({"capabilities": ()}, {"capabilities": ("payment_status",)},
                       {"capabilities": (Capability.PAYMENT_STATUS, Capability.PAYMENT_STATUS)},
                       {"max_clock_skew_seconds": True}, {"max_clock_skew_seconds": 901}):
            with self.subTest(values=values), self.assertRaises(ValueError):
                self.contract(**values).validate()

    def test_live_access_fails_closed_without_approvals(self):
        with self.assertRaises(LiveAccessDenied):
            assert_live_access_approved(institution_code="bkash", agreement_id=None,
                sandbox_uat_evidence=None, security_approval_id=None, production_approval_id=None)

    def test_payment_envelope_is_decimal_and_idempotent(self):
        result = validate_payment_request({"idempotency_key":"a"*24,"amount":"10.20",
            "currency":"bdt","beneficiary_ref":"masked-ref","maker_user_id":"maker-1"})
        self.assertEqual(result["amount"], "10.20")
        self.assertEqual(result["currency"], "BDT")

    def test_payment_envelope_rejects_zero_and_short_idempotency(self):
        payload = {"idempotency_key":"short","amount":"0","currency":"BDT",
            "beneficiary_ref":"x","maker_user_id":"m"}
        with self.assertRaises(ValueError):
            validate_payment_request(payload)

    def test_payment_envelope_rejects_non_string_fields_and_unicode_currency(self):
        base = {"idempotency_key":"a"*24,"amount":"10.20","currency":"BDT",
                "beneficiary_ref":"masked-ref","maker_user_id":"maker-1"}
        for key, value in (("amount", 10.2), ("currency", "BDট"), ("maker_user_id", 7)):
            payload = {**base, key: value}
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_payment_request(payload)

    def test_payment_envelope_rejects_non_object(self):
        with self.assertRaises(ValueError):
            validate_payment_request(None)


if __name__ == "__main__":
    unittest.main()
