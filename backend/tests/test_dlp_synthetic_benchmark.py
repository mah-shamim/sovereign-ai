import unittest

from app.security.data_controls import redact_unstructured_text


# Entirely synthetic fixtures. Each positive includes a known marker that the
# baseline must remove; negatives exercise ordinary text and near-miss formats.
POSITIVE_CASES = (
    ("email", "Contact demo.user@example.test", "demo.user@example.test"),
    ("bangla_phone", "যোগাযোগ ০১৭১২৩৪৫৬৭৮", "০১৭১২৩৪৫৬৭৮"),
    ("ascii_bd_phone", "Call +8801712345678", "+8801712345678"),
    ("numeric_identifier", "Synthetic ID ১২৩৪৫৬৭৮৯০১২৩৪৫", "১২৩৪৫৬৭৮৯০১২৩৪৫"),
    ("ascii_numeric_identifier", "Synthetic ID 1234567890123456", "1234567890123456"),
    ("bd_nid_10_digit", "NID: 1234567890", "1234567890"),
    ("bangla_nid_10_digit", "জাতীয় পরিচয়পত্র: ১২৩৪৫৬৭৮৯০", "১২৩৪৫৬৭৮৯০"),
    ("bank_account_label", "Account number: 1234-5678-9012", "1234-5678-9012"),
    ("passport_label", "Passport no: AB1234567", "AB1234567"),
    ("iban_label", "IBAN: GB82WEST12345698765432", "GB82WEST12345698765432"),
    ("payment_card_label", "Credit card number: 4111 1111 1111 1111", "4111 1111 1111 1111"),
    ("aws_key_id", "AWS AKIA1234567890ABCDEF", "AKIA1234567890ABCDEF"),
    ("github_token", "GitHub ghp_" + "a" * 36, "ghp_" + "a" * 36),
    ("slack_token", "Slack xoxb-1234567890-abcdef", "xoxb-1234567890-abcdef"),
    ("google_key", "Google AIza" + "A" * 35, "AIza" + "A" * 35),
    ("payment_secret", "Payment sk_live_" + "b" * 24, "sk_live_" + "b" * 24),
    ("payment_restricted_key", "Payment rk_test_" + "c" * 24, "rk_test_" + "c" * 24),
    ("pem_private_key", "-----BEGIN PRIVATE KEY-----\nsynthetic-private-material\n-----END PRIVATE KEY-----", "synthetic-private-material"),
    ("bearer", "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.secretvalue", "eyJhbGciOiJIUzI1NiJ9.secretvalue"),
    ("standalone_jwt", "Log token eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJzeW50aGV0aWMifQ.signaturevalue123", "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJzeW50aGV0aWMifQ.signaturevalue123"),
    ("labelled_secret", "api_key=synthetic-secret-value", "synthetic-secret-value"),
    ("refresh_token", "refresh_token: synthetic-refresh-value", "synthetic-refresh-value"),
    ("client_secret", "client-secret=synthetic-client-secret", "synthetic-client-secret"),
)

NEGATIVE_CASES = (
    "Ordinary support note with no credentials.",
    "Account suffix 12345 and branch code 012.",
    "hello@example is not a complete email address.",
    "AKIA1234567890ABCDE is a near miss, not a 16-character key suffix.",
    "ghp_short is not a token-shaped credential.",
    "A routine reference number is 20261207.",
    "Bangla reference ১২৩৪৫৬৭৮৯০১২ is below the configured identifier length.",
    "Routine reference 1234567890 has no sensitive label.",
    "Account suffix 1234567890 is not a full account number label.",
    "Passport appointment AB1234567 has no identifier label.",
    "Authorization: Bearer short is not a token-shaped bearer value.",
    "xoxb-short is not a token-shaped Slack credential.",
    "-----BEGIN PRIVATE KEY----- incomplete PEM block without an end marker",
    "eyJhbGciOiJIUzI1NiJ9.payload is a two-segment near miss.",
)

class SyntheticDLPBenchmarkTests(unittest.TestCase):
    def test_synthetic_positive_recall_is_complete(self):
        detected = 0
        for label, text, marker in POSITIVE_CASES:
            with self.subTest(label=label):
                output = redact_unstructured_text(text)
                self.assertNotIn(marker, output)
                self.assertIn("[REDACTED_", output)
                detected += 1
        self.assertEqual(detected, len(POSITIVE_CASES))

    def test_synthetic_benign_false_positive_rate_is_zero(self):
        unchanged = 0
        for text in NEGATIVE_CASES:
            with self.subTest(text=text):
                self.assertEqual(redact_unstructured_text(text), text)
                unchanged += 1
        self.assertEqual(unchanged, len(NEGATIVE_CASES))

    def test_benchmark_reports_explicit_fixture_denominators(self):
        # Keep the small fixture's scope visible; this is not a population estimate.
        self.assertEqual(len(POSITIVE_CASES), 23)
        self.assertEqual(len(NEGATIVE_CASES), 14)


if __name__ == "__main__":
    unittest.main()
