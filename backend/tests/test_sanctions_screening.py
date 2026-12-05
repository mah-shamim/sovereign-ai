import pytest

from app.services.sanctions_screening import name_similarity, normalize_import_entry, normalize_name


def test_normalize_name_is_unicode_aware_and_case_insensitive():
    assert normalize_name("  ACME—Holdings  ") == "acme holdings"
    assert normalize_name("ＡＣＭＥ") == "acme"


def test_similarity_detects_exact_and_near_candidates():
    assert name_similarity("ACME Holdings", "acme holdings") == 1.0
    assert name_similarity("ACME Holding", "ACME Holdings") > 0.8
    assert name_similarity("ACME Holdings", "Unrelated Person") < 0.5


def test_normalize_import_entry_preserves_alias_quality_and_identifiers():
    record = normalize_import_entry("UN_SC_CONSOLIDATED", {
        "source_id": "QDi.001", "names": [
            {"value": "Primary Name", "type": "primary"},
            {"value": "Alias", "type": "aka", "is_low_quality": True},
        ],
        "identifiers": [{"type": "passport", "value": "P123", "issuing_country": "BD"}],
        "programme": "UN 1267", "measures": ["asset_freeze"],
        "legal_basis": ["UNSCR 1267"], "payload_extra": {"original": "মূল নাম"},
    }, "https://example.test/source.xml")
    assert record["source_record_id"] == "QDi.001"
    assert record["primary_name"] == "Primary Name"
    assert record["names"][1]["is_low_quality"] is True
    assert record["identifiers"][0]["issuing_country"] == "BD"
    assert record["payload"]["payload_extra"]["original"] == "মূল নাম"


@pytest.mark.parametrize("entry", [{}, {"source_id": "1"}, {"source_id": "1", "names": []}])
def test_import_requires_stable_record_id_and_primary_name(entry):
    with pytest.raises(ValueError):
        normalize_import_entry("UN_SC_CONSOLIDATED", entry)


def test_import_rejects_non_list_identifiers():
    with pytest.raises(ValueError, match="identifiers_must_be_list"):
        normalize_import_entry("UN_SC_CONSOLIDATED", {
            "source_id": "1", "names": ["Test"], "identifiers": {"passport": "1"}
        })


def test_ofac_enhanced_feature_fields_map_to_typed_identifiers_and_programmes():
    record = normalize_import_entry("OFAC_NON_SDN_ENHANCED", {
        "source_id": "123",
        "names": [{"value": "Example Corp", "element": "name", "is_low_quality": False}],
        "sanctions_types": ["Non-SDN Menu-Based"],
        "sanctions_lists": ["Consolidated List"],
        "fields": {
            "feature.@featureTypeId": ["ISIN", "Registration Number"],
            "feature.value": ["US0000000001", "REG-77"],
        },
    })
    assert record["programme"] == "Non-SDN Menu-Based"
    assert record["list_id"] == "Consolidated List"
    assert record["identifiers"] == [
        {"type": "ISIN", "value": "US0000000001", "issuing_country": ""},
        {"type": "Registration Number", "value": "REG-77", "issuing_country": ""},
    ]
