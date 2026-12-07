import unittest

from app.security.data_controls import LineageChain, redact_unstructured_text


class DataControlsTests(unittest.TestCase):
    def test_redacts_sensitive_values_in_english(self):
        value = "email ariful@example.com phone +8801712345678 password=abc123"
        output = redact_unstructured_text(value)
        for secret in ("ariful@example.com", "+8801712345678", "abc123"):
            self.assertNotIn(secret, output)

    def test_redacts_bangladesh_phone_in_bangla_digits(self):
        value = "যোগাযোগ: ০১৭১২৩৪৫৬৭৮ অথবা +৮৮০১৭১২৩৪৫৬৭৮"
        output = redact_unstructured_text(value)
        self.assertNotIn("০১৭১২৩৪৫৬৭৮", output)
        self.assertNotIn("+৮৮০১৭১২৩৪৫৬৭৮", output)
        self.assertEqual(output.count("[REDACTED_PHONE]"), 2)

    def test_redacts_formatted_bangladesh_phone_numbers(self):
        samples = (
            "01712-345678",
            "01712 345678",
            "+880 1712-345678",
            "০১৭১২-৩৪৫৬৭৮",
            "+৮৮০ ১৭১২-৩৪৫৬৭৮",
        )
        for value in samples:
            with self.subTest(value=value):
                output = redact_unstructured_text(value)
                self.assertNotIn(value, output)
                self.assertIn("[REDACTED_PHONE]", output)

    def test_redacts_bearer_and_api_credentials(self):
        value = "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.secretvalue api_key=sk_test_123456"
        output = redact_unstructured_text(value)
        self.assertNotIn("eyJhbGciOiJIUzI1NiJ9.secretvalue", output)
        self.assertNotIn("sk_test_123456", output)

    def test_redacts_standalone_three_part_jwt(self):
        token = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJzeW50aGV0aWMifQ.signaturevalue123"
        output = redact_unstructured_text("Log event token=" + token)
        self.assertNotIn(token, output)
        self.assertIn("[REDACTED_JWT]", output)

    def test_does_not_redact_jwt_near_misses(self):
        samples = (
            "eyJhbGciOiJIUzI1NiJ9.payload",  # only two segments
            "eyJabc.def.ghi",  # segments are too short
            "routine.note.with.dots",
        )
        for value in samples:
            with self.subTest(value=value):
                self.assertEqual(redact_unstructured_text(value), value)

    def test_redacts_provider_specific_key_formats(self):
        samples = (
            ("AWS AKIA1234567890ABCDEF", "AKIA1234567890ABCDEF"),
            ("GitHub ghp_" + "a" * 36, "ghp_" + "a" * 36),
            ("Slack xoxb-" + "1234567890-" + "abcdef", "xoxb-" + "1234567890-" + "abcdef"),
            ("Google AIza" + "A" * 35, "AIza" + "A" * 35),
            ("Payment sk_live_" + "a" * 20, "sk_live_" + "a" * 20),
        )
        for value, secret in samples:
            with self.subTest(secret_prefix=secret[:8]):
                output = redact_unstructured_text(value)
                self.assertNotIn(secret, output)
                self.assertIn("[REDACTED_", output)

    def test_redacts_multiline_pem_private_key_block(self):
        value = "before\n-----BEGIN PRIVATE KEY-----\nsynthetic-private-material\n-----END PRIVATE KEY-----\nafter"
        output = redact_unstructured_text(value)
        self.assertNotIn("synthetic-private-material", output)
        self.assertIn("[REDACTED_PRIVATE_KEY]", output)
        self.assertIn("before", output)
        self.assertIn("after", output)

    def test_redacts_long_identifiers_written_with_bangla_digits(self):
        value = "NID নম্বর ১২৩৪৫৬৭৮৯০১২৩৪৫"
        output = redact_unstructured_text(value)
        self.assertNotIn("১২৩৪৫৬৭৮৯০১২৩৪৫", output)

    def test_redacts_contextual_national_and_financial_identifiers(self):
        samples = (
            ("NID: 1234567890", "1234567890", "[REDACTED_NATIONAL_ID]"),
            ("জাতীয় পরিচয়পত্র: ১২৩৪৫৬৭৮৯০", "১২৩৪৫৬৭৮৯০", "[REDACTED_NATIONAL_ID]"),
            ("Account number: 1234-5678-9012", "1234-5678-9012", "[REDACTED_ACCOUNT_NUMBER]"),
            ("অ্যাকাউন্ট নম্বর ১২৩৪৫৬৭৮৯০১২", "১২৩৪৫৬৭৮৯০১২", "[REDACTED_ACCOUNT_NUMBER]"),
            ("Passport no: AB1234567", "AB1234567", "[REDACTED_PASSPORT]"),
            ("IBAN: GB82WEST12345698765432", "GB82WEST12345698765432", "[REDACTED_IBAN]"),
            ("Credit card number: 4111 1111 1111 1111", "4111 1111 1111 1111", "[REDACTED_PAYMENT_CARD]"),
        )
        for value, sensitive, marker in samples:
            with self.subTest(value=value):
                output = redact_unstructured_text(value)
                self.assertNotIn(sensitive, output)
                self.assertIn(marker, output)

    def test_contextual_patterns_leave_unlabelled_numbers_and_near_misses(self):
        samples = (
            "Routine reference 1234567890.",
            "Account suffix 1234567890 is not a full account number label.",
            "Passport appointment AB1234567.",
            "Card suffix 4111 1111 1111 1111 was mentioned without a card label.",
        )
        for value in samples:
            with self.subTest(value=value):
                self.assertEqual(redact_unstructured_text(value), value)

    def test_does_not_redact_short_numbers_or_non_sensitive_text(self):
        value = "Account suffix 12345; branch code 012; hello@example"
        self.assertEqual(redact_unstructured_text(value), value)

    def test_rejects_non_text_input(self):
        with self.assertRaises(TypeError):
            redact_unstructured_text(None)

    def test_lineage_chain_verifies(self):
        chain = LineageChain()
        chain.append(tenant_id="t1", dataset_id="d1", action="ingest", source_ref="sha256:abc", actor_id="u1")
        chain.append(tenant_id="t1", dataset_id="d1", action="classify", source_ref="sha256:def", actor_id="u2")
        self.assertTrue(chain.verify())
        self.assertEqual(chain.events[1].previous_hash, chain.events[0].event_hash)

    def test_lineage_requires_actor(self):
        with self.assertRaises(ValueError):
            LineageChain().append(tenant_id="t", dataset_id="d", action="ingest", source_ref="x", actor_id="")


if __name__ == "__main__":
    unittest.main()
