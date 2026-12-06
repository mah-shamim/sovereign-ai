import unittest
from decimal import Decimal
from app.integrations.bangladesh.registry import BANKS, MFS_PROVIDERS, PAYMENT_RAILS, all_institutions, enabled_for_live
from app.integrations.bangladesh.reconciliation import Transaction, reconcile_transactions

class BangladeshRegistryTests(unittest.TestCase):
    def test_registry_has_bank_snapshot_mfs_and_rails(self):
        self.assertGreaterEqual(len(BANKS), 50)
        self.assertGreaterEqual(len(MFS_PROVIDERS), 10)
        self.assertEqual({r.code for r in PAYMENT_RAILS}, {"npsb","beftn","bacps","rtgs"})
        self.assertEqual(len({r.code for r in all_institutions()}), len(all_institutions()))
    def test_registry_never_enables_live_access(self):
        self.assertFalse(enabled_for_live("bkash"))
        self.assertFalse(enabled_for_live("npsb"))
    def test_decimal_parsing_is_exact(self):
        tx = Transaction.from_mapping({"transaction_id":"T1","amount":"10.10","currency":"BDT","status":"SUCCESS"})
        self.assertEqual(tx.amount, Decimal("10.10"))
    def test_clean_reconciliation(self):
        rows = [{"transaction_id":"T1","amount":"10.10","currency":"BDT","status":"SUCCESS"}]
        result = reconcile_transactions(rows, rows)
        self.assertTrue(result.clean)
        self.assertEqual(result.matched, ["T1"])
    def test_detects_missing_mismatch_and_duplicate(self):
        ledger = [
            {"transaction_id":"T1","amount":"10.00","currency":"BDT","status":"SUCCESS"},
            {"transaction_id":"T1","amount":"10.00","currency":"BDT","status":"SUCCESS"},
            {"transaction_id":"T2","amount":"4.00","currency":"BDT","status":"SUCCESS"},
            {"transaction_id":"T3","amount":"7.00","currency":"BDT","status":"PENDING"}]
        statement = [
            {"transaction_id":"T2","amount":"4.01","currency":"USD","status":"FAILED"},
            {"transaction_id":"T4","amount":"1.00","currency":"BDT","status":"SUCCESS"}]
        result = reconcile_transactions(ledger, statement)
        self.assertEqual(result.duplicate_ledger_ids, ["T1"])
        self.assertEqual(result.missing_in_statement, ["T3"])
        self.assertEqual(result.missing_in_ledger, ["T4"])
        self.assertEqual(len(result.amount_mismatches), 1)
        self.assertEqual(len(result.currency_mismatches), 1)
        self.assertEqual(len(result.status_mismatches), 1)
        self.assertTrue(result.requires_review)
    def test_invalid_amount_rejected(self):
        with self.assertRaises(ValueError):
            Transaction.from_mapping({"transaction_id":"T","amount":"NaN","currency":"BDT","status":"SUCCESS"})

if __name__ == "__main__":
    unittest.main()
