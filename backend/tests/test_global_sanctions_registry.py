from app.services.global_sanctions_registry import SOURCES, downloadable_sources, get_source, list_sources


def test_registry_has_distinct_jurisdictions_and_list_types():
    ids = {source.source_id for source in SOURCES}
    assert {"UN_SC_CONSOLIDATED", "OFAC_SDN", "OFAC_NON_SDN_ENHANCED", "EU_FINANCIAL",
            "UK_SANCTIONS", "CA_AUTONOMOUS", "AU_CONSOLIDATED",
            "BD_BFIU_DESIGNATIONS", "OPENSANCTIONS_GLOBAL"} <= ids
    assert get_source("OFAC_SDN").source_id != get_source("OFAC_NON_SDN_ENHANCED").source_id


def test_only_verified_fixed_download_sources_are_download_ready():
    ready = downloadable_sources()
    assert {source.source_id for source in ready} == {
        "UN_SC_CONSOLIDATED", "UK_SANCTIONS", "OFAC_SDN"
    }
    assert all(source.data_url.startswith("https://") for source in ready)


def test_bangladesh_and_aggregator_are_not_misrepresented_as_live_official_feeds():
    assert get_source("BD_BFIU_DESIGNATIONS").ingestion_status == "discovery_required"
    assert get_source("OPENSANCTIONS_GLOBAL").ingestion_status == "license_required"
    assert get_source("CA_AUTONOMOUS").ingestion_status == "schema_verification_required"
    assert get_source("AU_CONSOLIDATED").ingestion_status == "schema_verification_required"
    assert get_source("EU_FINANCIAL").ingestion_status == "schema_verification_required"
    assert len(list_sources()) == len(SOURCES)
