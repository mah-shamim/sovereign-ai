"""Curated official sanctions-source registry."""
from dataclasses import asdict, dataclass
from typing import Optional


@dataclass(frozen=True)
class SanctionsSource:
    source_id: str
    publisher: str
    jurisdiction: str
    list_name: str
    source_page: str
    data_url: Optional[str]
    format: str
    update_policy: str
    legal_scope: str
    ingestion_status: str
    notes: str


SOURCES = (
    SanctionsSource("UN_SC_CONSOLIDATED", "United Nations Security Council", "UN",
        "UN Security Council Consolidated List",
        "https://main.un.org/securitycouncil/en/content/un-sc-consolidated-list",
        "https://scsanctions.un.org/resources/xml/en/consolidated.xml", "XML/HTML/PDF",
        "publisher updates", "UN Security Council measures", "download_ready",
        "Preserve committee regime and measures; consolidated names are not one legal regime."),
    SanctionsSource("OFAC_SDN", "US Treasury / OFAC", "US",
        "Specially Designated Nationals and Blocked Persons List",
        "https://ofac.treasury.gov/sanctions-list-service",
        "https://www.treasury.gov/ofac/downloads/sdn.xml", "XML",
        "publisher updates", "US blocking sanctions and related programs", "download_ready",
        "Keep SDN distinct from non-SDN; include vessels and aircraft where supplied."),
    SanctionsSource("OFAC_NON_SDN_ENHANCED", "US Treasury / OFAC", "US",
        "Consolidated Non-SDN Sanctions List (Enhanced XML)",
        "https://sanctionslist.ofac.treas.gov/Home/ConsolidatedList",
        "https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/CONS_ENHANCED.XML",
        "XML+XSD", "publisher updates", "US non-SDN sanctions programs", "existing_ofac_importer",
        "Separate from SDN; preserve sanctionsType, sanctionsList and enhanced features."),
    SanctionsSource("EU_FINANCIAL", "European Commission DG FISMA", "EU",
        "EU Consolidated Financial Sanctions List",
        "https://finance.ec.europa.eu/eu-and-world/sanctions-restrictive-measures/overview-sanctions-and-related-resources_en",
        "https://webgate.ec.europa.eu/fsd/fsf/public/files/xmlFullSanctionsList_1_1/content?token=dG9rZW4tMjAxNw",
        "XML v1.1", "updated when necessary / Official Journal publication",
        "EU financial restrictive measures (principally asset freezes)",
        "schema_verification_required", "FSF is a financial-sanctions subset; Official Journal legal acts remain authoritative. XSD verification is required before activation."),
    SanctionsSource("UK_SANCTIONS", "UK Foreign, Commonwealth & Development Office", "UK",
        "UK Sanctions List", "https://www.gov.uk/government/publications/the-uk-sanctions-list",
        "https://sanctionslist.fcdo.gov.uk/docs/UK-Sanctions-List.csv", "CSV/XML/ODS/ODT/PDF",
        "publisher updates", "UK Sanctions and Anti-Money Laundering Act 2018", "download_ready",
        "Only current UK designation source since 2026-01-28; old OFSI consolidated list is retired."),
    SanctionsSource("CA_AUTONOMOUS", "Global Affairs Canada", "CA",
        "Consolidated Canadian Autonomous Sanctions List",
        "https://www.international.gc.ca/world-monde/international_relations-relations_internationales/sanctions/consolidated-consolide.aspx?lang=eng",
        "https://international.gc.ca/world-monde/assets/office_docs/international_relations-relations_internationales/sanctions/sema-lmes.xml",
        "XML/PDF", "as needed", "Canadian SEMA and JVCFOA regulations", "schema_verification_required",
        "Administrative reference only; verify the underlying regulation for applicable measures."),
    SanctionsSource("AU_CONSOLIDATED", "Australian Sanctions Office / DFAT", "AU",
        "Australian Sanctions Consolidated List",
        "https://www.dfat.gov.au/international-relations/security/sanctions/consolidated-list",
        "https://www.dfat.gov.au/sites/default/files/Australian_Sanctions_Consolidated_List.xlsx", "XLSX",
        "regular publisher updates", "Australian UN and autonomous sanctions laws",
        "schema_verification_required", "Parser validates documented workbook headers; live workbook compatibility must be verified before activation."),
    SanctionsSource("BD_BFIU_DESIGNATIONS", "Bangladesh Financial Intelligence Unit", "BD",
        "Bangladesh targeted financial sanctions / designated persons notices",
        "https://www.bfiu.org.bd/", None, "official notices / circulars", "publisher notices",
        "Bangladesh laws, orders and BFIU notices", "discovery_required",
        "No stable public machine-readable consolidated feed verified; do not scrape or infer a list."),
    SanctionsSource("OPENSANCTIONS_GLOBAL", "OpenSanctions (third-party aggregator)", "GLOBAL",
        "Consolidated Sanctions collection", "https://www.opensanctions.org/datasets/sanctions/",
        None, "licensed JSON/CSV", "third-party scheduled updates", "Aggregated source-specific sanctions datasets",
        "license_required", "Commercial use requires an appropriate licence; retain per-source provenance."),
)


def list_sources(include_notes: bool = True) -> list[dict]:
    rows = []
    for source in SOURCES:
        row = asdict(source)
        if not include_notes:
            row.pop("notes")
        rows.append(row)
    return rows


def get_source(source_id: str) -> SanctionsSource:
    for source in SOURCES:
        if source.source_id == source_id:
            return source
    raise KeyError(source_id)


def downloadable_sources() -> tuple[SanctionsSource, ...]:
    return tuple(source for source in SOURCES if source.data_url and source.ingestion_status == "download_ready")
