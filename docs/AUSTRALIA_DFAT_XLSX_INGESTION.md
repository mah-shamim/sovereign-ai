# Australia DFAT Consolidated List XLSX ingestion

## Official source and legal scope

- Publisher: Australian Sanctions Office, Department of Foreign Affairs and Trade.
- Source page: https://www.dfat.gov.au/international-relations/security/sanctions/consolidated-list
- Workbook URL: https://www.dfat.gov.au/sites/default/files/Australian_Sanctions_Consolidated_List.xlsx
- The workbook is an administrative consolidated reference covering Australian sanctions measures. It is not a global sanctions list and does not replace the underlying Australian legislation, regulations, instruments or official legal advice.
- The publisher's guide documents person, entity and vessel records; primary, alias and original-script names; strong/weak alias quality; dates and places of birth; citizenship; address; IMO number; committees; control date; instrument of designation; and measure flags.

## Import command

From `backend/`:

```bash
python -m app.scripts.fetch_official_sanctions_source \
  --source AU_CONSOLIDATED \
  --output /secure/path/au-consolidated-snapshot.json
```

The fetcher downloads only the configured DFAT HTTPS endpoint, enforces the existing publisher-host allowlist and download-size limit, and writes a snapshot only after parsing succeeds.

## Red-team input controls

The XLSX parser now:

- validates the ZIP container before handing it to openpyxl;
- requires the XLSX content-types and workbook members;
- limits ZIP members to 10,000, total uncompressed content to 200 MiB, and per-member compression ratio to 200:1;
- rejects encrypted ZIP members and malformed archives;
- uses read-only, data-only workbook loading and disables external link retention;
- rejects duplicate normalized column names and unknown header layouts;
- accepts only documented primary/alias/original-script name types and numeric primary / numeric-plus-letter alias references;
- rejects unknown entity types and conflicting types within a grouped designation;
- rejects ambiguous non-empty boolean values rather than silently interpreting them as false;
- retains original source rows and reference values for traceability.

The parser enforces the existing 40 MiB download limit and 500,000-row processing limit. These are defensive resource ceilings, not publisher schema guarantees.

## Validation status and activation gate

A fixture-based parser test demonstrates the documented column mapping and hostile-input rejection. It does **not** prove compatibility with every current DFAT workbook revision. The output deliberately reports `schema_verified: false`; the registry source remains `schema_verification_required`. Do not mark this source schema-verified or activate unattended ingestion until an authorized operator validates a current official workbook, records its SHA-256 and update metadata, and completes compliance review.

A name-screening result is a potential match for human review, not a legal determination. This importer does not freeze assets, reject payments, or take other autonomous enforcement action.

## Official references

- DFAT Consolidated List: https://www.dfat.gov.au/international-relations/security/sanctions/consolidated-list
- DFAT Guide to Australia's Consolidated List: https://www.dfat.gov.au/international-relations/security/sanctions/consolidated-list/guide-australias-consolidated-list


## Snapshot provenance

Every successful official-source download now records:

- SHA-256 of the exact downloaded bytes (`metadata.payload_sha256`);
- UTC retrieval timestamp (`metadata.retrieval.downloaded_at`);
- requested and final publisher URL (after redirect-host allowlist validation);
- publisher Content-Type and Content-Length response header;
- ETag and Last-Modified response headers when supplied;
- actual streamed payload size in bytes.

The ETag and Last-Modified values are publisher-provided metadata, not cryptographic proof of authenticity or freshness. The SHA-256 digest identifies the downloaded payload and supports later integrity comparison; it does not by itself prove the publisher's identity. Preserve snapshots and provenance together in access-controlled, tamper-evident storage. A successful retrieval is not equivalent to schema verification or legal approval.
