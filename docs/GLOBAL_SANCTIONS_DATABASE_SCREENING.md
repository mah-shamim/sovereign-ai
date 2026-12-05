# Global sanctions database and screening API

## Migration and data model

Alembic revision `0016_global_sanctions_screening` adds:
- Shared, versioned source snapshots and sanctions records. The API runtime role has SELECT only on this reference data.
- Tenant-RLS-protected screening query history.
- `sanctions.sources.read` and `sanctions.screen` permissions for platform admins, institution admins and compliance officers.

Every imported row keeps the original source payload, publisher record ID, source membership, alias metadata, identifiers, jurisdiction, programme, measures, legal basis, effective dates and payload hash. A refresh is inserted as a new snapshot in one database transaction; the previous active records are superseded only after every new record is inserted successfully.

## Import contract

The importer accepts a normalized JSON snapshot with `source`, `validation.valid=true`, `entry_count` and `entries[]`. Each entry needs a stable `source_id` (or `source_record_id`) and at least one name. Identifiers are structured objects with `type`, `value` and optional `issuing_country`. The complete original entry remains in `payload`.

Example:
```json
{
  "source": "UN_SC_CONSOLIDATED",
  "schema_version": "un-consolidated-xml-v1",
  "validation": {"valid": true},
  "entry_count": 1,
  "entries": [{
    "source_id": "QDi.001",
    "entity_type": "person",
    "names": [{"value": "Example Person", "type": "primary"}],
    "identifiers": [{"type": "passport", "value": "P123", "issuing_country": "BD"}],
    "programme": "UN 1267",
    "measures": ["asset_freeze"],
    "legal_basis": ["UNSCR 1267"]
  }]
}
```

Fetch the currently implemented official UN and UK sources (fixed publisher URLs only):
```bash
cd backend
python -m app.scripts.fetch_official_sanctions_source --source UN_SC_CONSOLIDATED --output /secure/path/un.json
python -m app.scripts.fetch_official_sanctions_source --source UK_SANCTIONS --output /secure/path/uk.json
```

Then import either validated snapshot:
```bash
cd backend
export SANCTIONS_IMPORT_DATABASE_URL='postgresql+psycopg://<dedicated-import-role>:<secret>@<db-host>/<db-name>'
python -m app.scripts.import_global_sanctions --source UN_SC_CONSOLIDATED --snapshot /secure/path/un.json
python -m app.scripts.import_global_sanctions --source UK_SANCTIONS --snapshot /secure/path/uk.json
```

Provision a dedicated importer database role outside the app, with only the required DML privileges. The two sanctions reference tables are shared public-reference data (not tenant-owned), so their protection is table-level least privilege: the API runtime role receives SELECT only and the importer role receives SELECT/INSERT/UPDATE only.
```sql
CREATE ROLE sanctions_importer LOGIN PASSWORD '<managed-secret>';
GRANT CONNECT ON DATABASE <database_name> TO sanctions_importer;
GRANT USAGE ON SCHEMA public TO sanctions_importer;
GRANT SELECT, INSERT, UPDATE ON sanctions_source_snapshots, sanctions_records TO sanctions_importer;
```
Do not use `sovereign_app`, a superuser, or migration credentials for routine ingestion. Keep the import credential out of source control and CI logs. The importer is deliberately separated from public HTTP endpoints.

The importer validates source identity, schema marker, record count, stable IDs, duplicate IDs and a 150 MiB file cap. Activation is atomic: a failed import leaves the previous active snapshot untouched. The separate fetch CLI currently supports fixed official UN XML and UK CSV endpoints. The existing OFAC Enhanced XML workflow produces its own schema-validated snapshot. Other jurisdictions still need dedicated fetchers/parsers. Publisher digital-signature verification and refresh scheduling remain separate required work.

## API

All routes require authenticated permissions:
- `GET /api/v1/sanctions/sources` — source catalogue and last successful snapshot metadata; requires `sanctions.sources.read`.
- `POST /api/v1/sanctions/screen` — exact identifier/name and bounded name-candidate screening; requires `sanctions.screen`.

Example request:
```json
{
  "subject_type": "person",
  "subject_name": "Example Person",
  "identifiers": [{"type": "passport", "value": "P123"}]
}
```

The result is an advisory candidate list with source, list, programme, measures, identifiers and match reasons. Outcomes are `possible_match`, `no_match_in_available_sources`, or `insufficient_data`. The API deliberately never reports a global `no_match`: if no source snapshots are loaded it returns `insufficient_data`, and otherwise a no-candidate result is explicitly limited to the source IDs returned in `sources_scanned`. Candidate matching is not a legal determination. A name match is not proof of designation; human compliance review must verify official current records, applicable law, ownership/control, licences and exemptions. The API never blocks a transaction, freezes an account or changes a customer record.

## Coverage status

Implemented source adapters: OFAC Non-SDN Enhanced XML (official XSD validation), UN Security Council Consolidated XML (secure structural validation), and UK Sanctions List CSV (official field guide/header validation). The fetch CLI supports UN and UK; the OFAC importer has its own download/validation CLI. Canada, OFAC SDN, EU, Australia and Bangladesh remain pending. A source is not operationally loaded until a successful snapshot is activated and visible from the API.

## Operational limitations

- No automatic scheduler, stale-feed alerting, source-specific fetcher or live publisher schema validation is delivered here.
- No fuzzy matching score is calibrated or approved for automated decisions. The simple similarity value is candidate triage only.
- Source snapshots are shared reference data; screening history is tenant-isolated by forced RLS.
- No production database migration or deployment is performed by this change.
