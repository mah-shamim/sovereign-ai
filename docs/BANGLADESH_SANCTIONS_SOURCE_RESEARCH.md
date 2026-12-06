# Bangladesh sanctions-source discovery (red-team review)

**Review date:** 2026-12-06  
**Status:** Discovery evidence collected; no public, stable, machine-readable domestic designation feed verified.  
**Activation:** Disabled. Do not create a live importer from circular-page scraping or infer designations from prose.

## Executive finding

The public BFIU website exposes legislation/circulars, guidance notes and general download links. The pages reviewed did not expose a documented, versioned, machine-readable consolidated domestic designation file, stable sanctions API, XML/CSV/XLSX schema, publisher checksum, or feed contract suitable for automated ingestion.

This is a bounded discovery result, not proof that no government-held electronic schedule exists. The Bangladesh Bank/BFIU guidance describes domestic designations and identifies government focal-point responsibilities; access to operational schedules may be distributed through official channels rather than a public feed.

## Official evidence reviewed

1. **BFIU home page** — describes BFIU's AML/CFT/PF intelligence and supervisory role: https://bfiu.org.bd/
2. **BFIU circular index** — public circular archive with dated circular entries and downloadable documents: https://bfiu.org.bd/index.php/legislation/circular
3. **BFIU guidance index** — includes guidance on implementation of UN Security Council resolutions concerning targeted financial sanctions, travel ban and arms embargo: https://bfiu.org.bd/index.php/legislation/guidanceNote
4. **BFIU download links** — publicly listed CTR form, STR form and goAML user manual; no sanctions-list feed is documented on this page: https://www.bfiu.org.bd/index.php/others/downloadlinks
5. **Bangladesh Bank / BFIU guideline on implementation of UNSC resolutions** — explains the targeted sanctions regime, relevant designation categories (including UN lists and domestic designations for UNSCR 1373), and the roles of MOHA, BFIU and law-enforcement focal points. https://www.bb.org.bd/aboutus/regulationguideline/aml/mofa_bfiu_guideline.pdf
6. **UN Security Council Consolidated List** — official XML/HTML/PDF source already tracked separately by this platform. UN records retain their own committee/regime and measure context; importing the UN source does not establish that the domestic Bangladesh designation schedule is complete. https://main.un.org/securitycouncil/en/content/un-sc-consolidated-list

## What this means for the platform

- Keep `BD_BFIU_DESIGNATIONS` at `discovery_required`; do not mark it as an active feed or importer.
- Continue importing the official UN Security Council consolidated list through the separate `UN_SC_CONSOLIDATED` source adapter.
- Do not scrape circular titles/PDFs and convert them into named designated parties without an official schedule, a legally reviewed extraction process and source-level provenance.
- Do not infer domestic designation, listing date, delisting, asset-freeze scope or legal effect from a circular's title or a general guideline.
- Do not automatically block payments, freeze accounts or take enforcement actions from any name match. Screening remains advisory with human compliance/legal review.

## Evidence required before a Bangladesh adapter can be approved

Obtain written confirmation from BFIU / Bangladesh Bank or the legally designated focal authority of:

1. The competent publisher and authoritative source for domestic designations and amendments/delistings.
2. Whether an authorized electronic schedule can be provided to reporting organizations and under what access conditions.
3. A stable official delivery channel (authenticated API, signed file, controlled portal export or documented email distribution) and its permitted automation terms.
4. A formal data dictionary/schema, encoding and original-script handling requirements.
5. Stable record identifiers, alias semantics, entity types, identifiers, addresses, listing/effective dates, legal basis and measure codes.
6. Publication/update timestamps, revision history, correction/delisting semantics and integrity controls (digital signature or publisher checksum).
7. Retention, redistribution, confidentiality, privacy and audit requirements.
8. Legal review confirming how domestic designations interact with UN Security Council measures and Bangladesh law.

## Acceptance gates

An implementation proposal must include a source-owner attestation, a pinned schema or signed data contract, representative authorized fixtures, integrity verification, duplicate/revision/delisting tests, provenance preservation, and a human-review workflow. Until then the source remains discovery-only.

## Important distinction

The UN Security Council Consolidated List is an official international source and is separately integrated. It is not a substitute for a verified domestic Bangladesh designation schedule. Likewise, BFIU's public circular archive and guidance are regulatory materials, not themselves a normalized list of designated persons/entities.
