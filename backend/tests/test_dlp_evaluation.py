import unittest

from app.security.dlp_evaluation import evaluate_dlp_cases


class DLPEvaluationTests(unittest.TestCase):
    def test_confusion_matrix_and_metrics_for_synthetic_corpus(self):
        cases = [
            {"text": "email demo@example.test", "contains_sensitive": True},
            {"text": "routine note", "contains_sensitive": False},
            {"text": "phone ০১৭১২৩৪৫৬৭৮", "contains_sensitive": True},
            {"text": "short ref 12345", "contains_sensitive": False},
        ]
        report = evaluate_dlp_cases(cases)
        self.assertEqual(report["cases"], 4)
        self.assertEqual(report["confusion_matrix"], {
            "true_positive": 2, "false_positive": 0,
            "true_negative": 2, "false_negative": 0,
        })
        self.assertEqual(report["metrics"]["precision"], 1.0)
        self.assertEqual(report["metrics"]["recall"], 1.0)
        self.assertEqual(report["metrics"]["specificity"], 1.0)
        self.assertEqual(report["metrics"]["f1"], 1.0)
        self.assertEqual(report["metrics"]["accuracy"], 1.0)

    def test_false_positive_and_false_negative_are_counted(self):
        report = evaluate_dlp_cases([
            {"text": "routine note", "contains_sensitive": True},
            {"text": "phone ০১৭১২৩৪৫৬৭৮", "contains_sensitive": False},
        ])
        self.assertEqual(report["confusion_matrix"], {
            "true_positive": 0, "false_positive": 1,
            "true_negative": 0, "false_negative": 1,
        })
        self.assertEqual(report["metrics"]["precision"], 0.0)
        self.assertEqual(report["metrics"]["recall"], 0.0)
        self.assertEqual(report["metrics"]["specificity"], 0.0)
        self.assertEqual(report["metrics"]["f1"], None)

    def test_empty_corpus_rejected(self):
        with self.assertRaises(ValueError):
            evaluate_dlp_cases([])

    def test_invalid_record_and_label_rejected(self):
        for cases in ([None], [{"text": "abc", "contains_sensitive": "yes"}],
                      [{"text": 123, "contains_sensitive": True}]):
            with self.subTest(cases=cases), self.assertRaises(ValueError):
                evaluate_dlp_cases(cases)


if __name__ == "__main__":
    unittest.main()
