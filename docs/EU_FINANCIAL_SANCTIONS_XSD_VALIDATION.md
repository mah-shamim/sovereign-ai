# EU Financial Sanctions Files XML v1.1 schema validation

## Current security posture

The EU FSF adapter always performs secure XML structural checks. It only sets `validation.schema_verified=true` after the input has been validated against a locally supplied, SHA-256-pinned XSD. The sanctions importer already refuses EU snapshots unless that flag is true.

The Commission's FSF documentation identifies XML v1.1 as an XML file based on an XSD and exposes the corresponding XSD download in the FSF file area. Access to the crawler/download settings is tied to the user's FSF portal session/token. Obtain the XSD through an authorized Commission FSF portal account; do not scrape session tokens, commit tokens, or put them in source code, command history shared with others, CI logs, or repository files.

Official background:
- EU FSF dataset and v1.1 distribution: https://data.europa.eu/data/datasets/consolidated-list-of-persons-groups-and-entities-subject-to-eu-financial-sanctions
- Commission FSF XML structure help: https://ec.europa.eu/external_relations/cfsp/sanctions/list/version4/global/help_online/process_data_structure.html
- Commission FSF user manual (download/XSD area): https://circabc.europa.eu/d/a/workspace/SpacesStore/9cf02a9e-7604-4178-a21d-d0b6bdcb4114/MA_FSF_EN.pdf

## Local validation workflow

1. Sign in to the Commission Financial Sanctions Files portal using an authorized account.
2. Download the **XSD for XML v1.1** from the same version row as the XML v1.1 file.
3. Store the XSD outside the repository in a controlled, read-only location.
4. Calculate its SHA-256 locally:
   ```bash
   sha256sum /secure/path/xsdFullSanctionsList_1_1.xsd
   ```
5. Fetch and normalize the official XML using the exact local XSD and the independently calculated digest:
   ```bash
   cd backend
   python -m app.scripts.fetch_official_sanctions_source \
     --source EU_FINANCIAL \
     --output /secure/path/eu-financial-snapshot.json \
     --eu-xsd /secure/path/xsdFullSanctionsList_1_1.xsd \
     --eu-xsd-sha256 YOUR_64_CHARACTER_SHA256
   ```
6. Inspect the resulting JSON validation block. It must report:
   - `schema_verified: true`
   - `schema_validation_method: pinned_local_xsd`
   - `xsd_sha256` equal to the digest calculated from the downloaded schema.
7. Only then may the existing dedicated sanctions importer accept the snapshot. Follow institutional approval, source freshness, legal review and maker-checker controls before operational activation.

## Fail-closed behaviour

- Missing XSD or missing digest: structural-only result; `schema_verified=false`.
- Only one of XSD path/digest supplied: reject.
- Wrong digest, invalid XSD, schema-invalid XML, or unsupported external XSD dependencies: reject.
- XSD must be a local file no larger than 5 MiB and its SHA-256 must match the supplied pin.
- XML parsing and XSD parsing disable DTDs, entity resolution and network access.
- XSD include/import/redefine/override dependencies are rejected. If the Commission publishes a multi-file schema set, each dependency must be independently pinned and reviewed before support is added; this implementation does not fetch remote schemas.
- The importer remains the final gate and requires `schema_verified=true` for EU Financial snapshots.

## Legal and coverage boundary

The EU Financial Sanctions Files are a consolidated financial-sanctions list, principally for asset-freeze measures. They are not the complete universe of EU restrictive measures. Verify applicable Official Journal acts and legal scope independently. A screening match is a review lead, not an automatic legal conclusion or payment-block instruction.
