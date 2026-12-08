#!/usr/bin/env python3
"""Evaluate a labelled JSONL DLP corpus; print aggregate counts only.

Input schema per line: {"text": "...", "contains_sensitive": true|false}
The tool never prints, logs, or persists input text or per-record results.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.security.dlp_evaluation import evaluate_dlp_cases  # noqa: E402

MAX_INPUT_BYTES = 10 * 1024 * 1024
MAX_RECORDS = 100_000
MAX_TEXT_CHARS = 1_000_000


def _reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Reject ambiguous JSON objects instead of silently accepting last-key-wins."""
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def load_cases(path: Path) -> list[dict[str, object]]:
    try:
        with path.open("rb") as stream:
            raw = stream.read(MAX_INPUT_BYTES + 1)
    except OSError:
        raise ValueError("input file cannot be accessed") from None
    if not raw or len(raw) > MAX_INPUT_BYTES:
        raise ValueError("input must be between 1 byte and 10 MiB")
    try:
        content = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError("input must be UTF-8 encoded") from None

    cases: list[dict[str, object]] = []
    for line_number, line in enumerate(content.splitlines(), start=1):
        if len(cases) >= MAX_RECORDS and line.strip():
            raise ValueError("input exceeds the 100,000-record limit")
        if len(line) > MAX_TEXT_CHARS + 4096:
            raise ValueError(f"record {line_number} exceeds the size limit")
        if not line.strip():
            continue
        try:
            item = json.loads(line, object_pairs_hook=_reject_duplicate_keys)
        except json.JSONDecodeError:
            raise ValueError(f"record {line_number} is not valid JSON") from None
        except ValueError:
            raise ValueError(f"record {line_number} contains duplicate JSON fields") from None
        if not isinstance(item, dict):
            raise ValueError(f"record {line_number} must be a JSON object")
        if set(item) != {"text", "contains_sensitive"}:
            raise ValueError(f"record {line_number} must contain only text and contains_sensitive")
        if not isinstance(item["text"], str) or len(item["text"]) > MAX_TEXT_CHARS:
            raise ValueError(f"record {line_number} text must be a string up to 1 MiB")
        if not isinstance(item["contains_sensitive"], bool):
            raise ValueError(f"record {line_number} contains_sensitive must be boolean")
        cases.append(item)
    if not cases:
        raise ValueError("input contains no labelled records")
    return cases


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="UTF-8 JSONL file with independently labelled examples")
    args = parser.parse_args()
    try:
        report = evaluate_dlp_cases(load_cases(args.input))
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
