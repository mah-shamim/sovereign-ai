# Global sanctions source integration

## Scope and safety

This registry is the first global-source integration increment. It distinguishes official national/international lists from third-party aggregators and records each source's legal scope. It does NOT claim that the platform already contains every world's designation record.

Sanctions are jurisdiction-specific. A consolidated name match is a screening lead, not a legal conclusion. The system must never automatically freeze, reject, close, or block an account or payment. A trained compliance reviewer must inspect identifiers, aliases, dates, programme/list, ownership/control, applicable law, licences/exemptions and current legal instruments.

## Source coverage registry

| Source ID | Jurisdiction | Publisher/list | Format | Current integration status |
|---|---|---|---|---|
| UN_SC_CONSOLIDATED | UN | UN Security Council Consolidated List | XML/HTML/PDF | Secure XML adapter + fixture tests; importer CLI available |
| OFAC_SDN | US | OFAC SDN | XML | XML parser + fixture tests; importer gate available; live schema verification required |
| OFAC_NON_SDN_ENHANCED | US | OFAC Non-SDN Enhanced | XML + XSD | Existing importer in backend/app/services/ofac_enhanced_sanctions.py |
| EU_FINANCIAL | EU | European Commission DG FISMA Financial Sanctions Files | XML v1.1 | Structural parser + fixture tests; importer blocked pending official XSD verification |
| UK_SANCTIONS | UK | UK Sanctions List | CSV/XML/ODS/ODT/PDF | CSV adapter based on official format guide; importer CLI available |
| CA_AUTONOMOUS | Canada | Global Affairs Canada autonomous list | XML/PDF | Conservative parser; schema verification required before import |
| AU_CONSOLIDATED | Australia | DFAT Consolidated List | XLSX | Documented-column parser + fixture tests; live workbook verification required |
| BD_BFIU_DESIGNATIONS | Bangladesh | BFIU / competent domestic designation authorities | Official notices/schedules; format and access not verified | Discovery-only; no public stable machine-readable domestic designation feed verified; no importer |
| OPENSANCTIONS_GLOBAL | Global aggregator | OpenSanctions Consolidated Sanctions | JSON/CSV | Licence required for commercial use; optional, never primary law |

OpenSanctions reports 94 source datasets in its global collection, but business use requires a suitable licence. Preserve original publisher/source identifiers and URLs. Do not treat an aggregator match score as a legal determination.

## Source-of-truth rules

1. UN records retain their sanctions committee/regime and measure details. A name on the UN consolidated list does not imply every regime applies.
2. OFAC SDN and OFAC Non-SDN remain separate datasets. Non-SDN records must not be silently promoted to SDN/blocking status.
3. EU designations must be traceable to the applicable Official Journal legal act.
4. Since 2026-01-28 the UK Sanctions List is the only current UK designation source. The old OFSI Consolidated List is retired and must not be polled as a current feed.
5. Canada's consolidated list is an administrative reference; the applicable regulation is authoritative.
6. Australia's list covers Australian sanctions law, not all other countries' lists.
7. Bangladesh domestic designations require confirmation from BFIU / Bangladesh Bank and the legally competent focal authority. Public BFIU circular and guidance pages are regulatory materials, not a verified normalized designation feed. See [Bangladesh sanctions-source discovery](BANGLADESH_SANCTIONS_SOURCE_RESEARCH.md).
8. Third-party aggregator records are supplementary. Preserve provenance, licensing metadata, source timestamps and delisting/revocation history.

## Normalized record contract (target)

Every source-specific adapter should map to a common envelope while retaining the complete original source payload:

- source_id, publisher, jurisdiction, list_id, programme_id
- source_record_id, entity_type (person, organization, vessel, aircraft, other)
- primary_names[], aliases[] (alias quality/type and original script)
- identifiers[] (type, value, issuing country, validity dates)
- addresses[], nationalities[], dates_of_birth[], places_of_birth[]
- measures[], legal_basis[], listed_at, effective_from, effective_to, status
- source_url, source_updated_at, retrieved_at, payload_sha256, parser_version
- raw_payload or immutable object-storage reference

Never merge away source-specific list membership, programme, measures, legal basis, or alias-quality attributes. Keep historical versions and explicit delisting/revocation events.

## Import pipeline target

source registry -> fixed HTTPS fetcher -> size/content-type limits -> SHA-256 + publisher signature/checksum verification -> source-specific schema validation -> quarantine/raw immutable archive -> normalized staging -> duplicate/entity resolution -> reviewer-approved activation -> tenant-safe screening index.

Use allowlisted publisher hosts, no user-supplied URLs, no arbitrary redirects, no DTD/external entities, bounded downloads, atomic activation, idempotent source IDs, rollback to the previous known-good snapshot, and stale-feed alerts. A failed/invalid refresh must never replace the last known-good dataset.

## Screening target

- Exact identifiers and high-confidence name/alias matches first; fuzzy matching only generates candidates.
- Compare entity type, DOB, country, address, registration number, vessel IMO and other identifiers where available.
- Return per-source candidate, matched attributes, missing attributes, list/programme/measures, timestamps, source freshness and reason codes.
- Distinguish possible_match, false_positive_reviewed, confirmed_match, no_match and insufficient_data.
- Require maker-checker approval for operational disposition and a full tenant audit trail.
- Never autonomously deny transactions, freeze accounts or block assets.

## Current limitations

The repository now contains source-specific parsers for OFAC Non-SDN Enhanced XML, OFAC SDN XML, UN Security Council Consolidated XML, UK Sanctions List CSV, Canada XML, Australia DFAT XLSX and EU Financial Sanctions Files XML v1.1. The EU parser preserves logical IDs, EU reference numbers, aliases/strength, subject type, identifiers, addresses, birth data, citizenship, contact information and Official Journal regulation references. EU FSF import is intentionally blocked until the current publisher XSD is independently obtained and validated. The fixed-source fetch CLI supports EU_FINANCIAL. The shared sanctions database, tenant-isolated screening API and normalized snapshot importer remain in place.

EU FSF, Canada XML and Australia XLSX parsers are intentionally marked schema-unverified until current publisher XSD/workbook schemas are independently checked; unknown or changed layouts fail closed and their importers refuse activation. EU FSF is a financial-sanctions list (principally asset freezes), not the complete EU restrictive-measures universe; relevant Official Journal legal acts remain authoritative and may include measures not represented in FSF. The first EU name is retained as a display primary only; the source does not label it as legally primary. Bangladesh is discovery-only: the reviewed public BFIU pages expose circulars, guidance and general downloads, but no stable public machine-readable domestic designation feed or schema was verified. The detailed evidence and acceptance gates are documented in [BANGLADESH_SANCTIONS_SOURCE_RESEARCH.md](BANGLADESH_SANCTIONS_SOURCE_RESEARCH.md). OpenSanctions commercial use requires a suitable licence.

No automated refresh scheduler, stale-feed alerting, publisher signature verification, calibrated entity-resolution model, or production activation is included. The source catalogue must not be interpreted as a statement that every listed jurisdiction has been imported. The screening endpoint explicitly reports the sources actually loaded and never claims a global no-match.

## Official references

- UN Security Council Consolidated List: https://main.un.org/securitycouncil/en/content/un-sc-consolidated-list
- OFAC Sanctions List Service: https://ofac.treasury.gov/sanctions-list-service
- OFAC Non-SDN Consolidated List: https://sanctionslist.ofac.treas.gov/Home/ConsolidatedList
- EU restrictive measures: https://finance.ec.europa.eu/eu-and-world/sanctions-restrictive-measures/overview-sanctions-and-related-resources_en
- EU Financial Sanctions Files XML v1.1: https://webgate.ec.europa.eu/fsd/fsf/public/files/xmlFullSanctionsList_1_1/content
- EU FSF XML structure and field definitions: https://ec.europa.eu/external_relations/cfsp/sanctions/list/version4/global/help_online/process_data_structure.html
- UK Sanctions List: https://www.gov.uk/government/publications/the-uk-sanctions-list
- Canada Consolidated Autonomous Sanctions List: https://www.international.gc.ca/world-monde/international_relations-relations_internationales/sanctions/consolidated-consolide.aspx?lang=eng
- Australia Consolidated List: https://www.dfat.gov.au/international-relations/security/sanctions/consolidated-list
- Australia Consolidated List field guide: https://www.dfat.gov.au/international-relations/security/sanctions/consolidated-list/guide-australias-consolidated-list
- BFIU official circular archive: https://bfiu.org.bd/index.php/legislation/circular
- BFIU guidance index: https://bfiu.org.bd/index.php/legislation/guidanceNote
- Bangladesh Bank / BFIU guideline on implementation of UNSC resolutions: https://www.bb.org.bd/aboutus/regulationguideline/aml/mofa_bfiu_guideline.pdf
- OpenSanctions dataset and licensing: https://www.opensanctions.org/datasets/sanctions/


## Regression hardening

The OFAC Enhanced XML normalizer now retains complete nested element paths (for example, feature.value) rather than flattening child values onto their parent key. This preserves typed identifier/feature semantics and fixes the unit-test regression discovered during the prior OFAC importer merge.
