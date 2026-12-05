# OFAC Consolidated Sanctions List — Enhanced XML ingestion

## Official source

This importer targets the U.S. Treasury Office of Foreign Assets Control (OFAC) **Consolidated Sanctions List**, non-SDN data, in its Enhanced XML standard:

- XML: https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/CONS_ENHANCED.XML
- XSD: https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/ENHANCED_XML.xsd
- Publisher landing page: https://sanctionslist.ofac.treas.gov/Home/ConsolidatedList

The official Enhanced XML includes structured names and metadata such as sanctions type, list membership and typed features that are not represented fully in legacy primary-name CSV exports. The file is a non-SDN consolidated dataset; it is **not** the OFAC SDN List and does not represent every global sanctions regime.

## Run

From the backend directory in the project environment:

```bash
python -m app.scripts.import_ofac_enhanced
```

Optional paths:

```bash
python -m app.scripts.import_ofac_enhanced \
  --workdir ./var/ofac-import \
  --output ./var/ofac-import/snapshot.json
```

The command downloads the fixed official XML and XSD endpoints, enforces byte limits, parses XML with DTD/entity resolution and network access disabled, validates the XML against the downloaded XSD, then writes a normalized JSON snapshot using atomic file replacement. It records SHA-256 hashes for both source artifacts and retains enhanced fields in each entry. The generated snapshot may contain sensitive personal identifiers and must be protected as compliance data; do not commit it or publish it in an image.

## Enhanced data preservation

Each designation retains:
- Source identifier and source attributes.
- Name elements in source order, including per-name attributes such as low-quality flags.
- Sanctions type and sanctions-list membership.
- All nested XML leaf values and attributes under a path-keyed `fields` object, including typed feature values and date metadata.

The importer deliberately does not decide whether a match is a true sanctions hit. Name-only or fuzzy matches are candidates for human review. A sanctions screening decision must consider identifiers, list membership, applicable legal restrictions, ownership/control rules, false-positive adjudication and the institution's jurisdictional obligations.

## Red-team boundaries / remaining work

- This change provides a secure, schema-validated source ingestion and snapshot export. It does not yet persist records in tenant-scoped PostgreSQL tables, provide a screening API, schedule refreshes, process OFAC delta files, or produce analyst cases.
- The official XSD is downloaded from the fixed OFAC publisher endpoint; validation fails closed if the schema or document is invalid.
- The snapshot is a point-in-time copy. Operators must retain source hash, publication metadata and prior snapshots for reproducibility.
- This source alone is insufficient for global compliance. Add SDN, UN, UK, EU and other applicable regimes as separately versioned sources.
- Do not automatically reject customers, freeze accounts or block transactions based only on an automated name match.
