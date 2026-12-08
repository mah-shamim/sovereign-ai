import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
TOOL_PATH = REPO_ROOT / "tools" / "dlp_evaluate.py"
SPEC = importlib.util.spec_from_file_location("dlp_evaluate_tool", TOOL_PATH)
dlp_tool = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(dlp_tool)


class DLPEvaluationInputTests(unittest.TestCase):
    def write_input(self, raw: bytes) -> Path:
        temporary = tempfile.NamedTemporaryFile(delete=False)
        self.addCleanup(Path(temporary.name).unlink, missing_ok=True)
        temporary.write(raw)
        temporary.close()
        return Path(temporary.name)

    def test_accepts_valid_utf8_jsonl_and_returns_records(self):
        path = self.write_input(
            b'{"text":"routine note","contains_sensitive":false}\n'
            b'{"text":"demo@example.test","contains_sensitive":true}\n'
        )
        cases = dlp_tool.load_cases(path)
        self.assertEqual(len(cases), 2)
        self.assertTrue(cases[1]["contains_sensitive"])

    def test_rejects_duplicate_json_fields(self):
        path = self.write_input(
            b'{"text":"routine note","contains_sensitive":false,"contains_sensitive":true}\n'
        )
        with self.assertRaisesRegex(ValueError, "duplicate JSON fields"):
            dlp_tool.load_cases(path)

    def test_rejects_extra_fields_and_non_boolean_labels(self):
        invalid = (
            b'{"text":"routine note","contains_sensitive":false,"tenant":"demo"}\n',
            b'{"text":"routine note","contains_sensitive":"false"}\n',
        )
        for raw in invalid:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                dlp_tool.load_cases(self.write_input(raw))

    def test_rejects_invalid_utf8_and_malformed_json(self):
        for raw in (b"\xff", b'{"text":'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                dlp_tool.load_cases(self.write_input(raw))

    def test_rejects_input_over_hard_byte_limit(self):
        path = self.write_input(b"x" * (dlp_tool.MAX_INPUT_BYTES + 1))
        with self.assertRaisesRegex(ValueError, "10 MiB"):
            dlp_tool.load_cases(path)

    def test_empty_or_blank_only_input_rejected(self):
        for raw in (b"", b"\n  \r\n"):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                dlp_tool.load_cases(self.write_input(raw))


if __name__ == "__main__":
    unittest.main()
