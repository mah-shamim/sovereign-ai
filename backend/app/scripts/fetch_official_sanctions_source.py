"""Fetch and normalize one supported official sanctions source to a snapshot JSON."""
import argparse
import json

from app.services.official_sanctions_adapters import fetch_official_snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, choices=["UN_SC_CONSOLIDATED", "UK_SANCTIONS", "OFAC_SDN", "CA_AUTONOMOUS", "AU_CONSOLIDATED", "EU_FINANCIAL"])
    parser.add_argument("--output", required=True)\n    parser.add_argument("--eu-xsd", help="Local official EU FSF v1.1 XSD file (downloaded through the Commission FSF portal)")\n    parser.add_argument("--eu-xsd-sha256", help="Expected SHA-256 pin for the local EU XSD")
    args = parser.parse_args()
    print(json.dumps(fetch_official_snapshot(args.source, args.output, eu_xsd_path=args.eu_xsd,\n                                         eu_xsd_sha256=args.eu_xsd_sha256), indent=2))


if __name__ == "__main__":
    main()
