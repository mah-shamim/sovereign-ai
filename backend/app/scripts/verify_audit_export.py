"""Verify an audit export JSON file without database access.

Usage: python -m app.scripts.verify_audit_export path/to/export.json
"""
import argparse
import json
from pathlib import Path
from app.core.audit_export import verify_audit_export


def main():
    parser = argparse.ArgumentParser(description="Verify a Sovereign AI audit export")
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    payload = json.loads(args.file.read_text(encoding="utf-8"))
    result = verify_audit_export(payload)
    print(json.dumps(result, indent=2, sort_keys=True))
    raise SystemExit(0 if result["valid"] is True else 2)


if __name__ == "__main__":
    main()
