"""Download, XSD-validate and normalize OFAC CONS_ENHANCED.XML."""
import argparse
import json
from pathlib import Path

from app.services.ofac_enhanced_sanctions import (
    download_official_files, write_snapshot, SanctionsImportError,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", default="./var/ofac-import")
    parser.add_argument("--output", default="./var/ofac-import/snapshot.json")
    args = parser.parse_args()
    try:
        xml_path, xsd_path, metadata = download_official_files(args.workdir)
        result = write_snapshot(str(xml_path), str(xsd_path), args.output, metadata)
        print(json.dumps({"status": "validated", **result}, ensure_ascii=False, sort_keys=True))
        return 0
    except SanctionsImportError as exc:
        print(json.dumps({"status": "failed", "reason": str(exc)}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
