import json
import pytest

from app.scripts.import_global_sanctions import import_snapshot


def _write_snapshot(path, **overrides):
    payload = {
        "source": "UN_SC_CONSOLIDATED",
        "schema_version": "un-consolidated-xml-v1",
        "validation": {"valid": True, "data_as_of": "2026-12-01"},
        "entry_count": 1,
        "entries": [{"source_id": "QDi.001", "names": ["Example Person"]}],
        "metadata": {},
    }
    payload.update(overrides)
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_import_rejects_source_mismatch_before_database_connection(tmp_path):
    path = _write_snapshot(tmp_path / "wrong.json", source="OFAC_SDN")
    with pytest.raises(ValueError, match="snapshot_source_id_mismatch"):
        import_snapshot(str(path), "UN_SC_CONSOLIDATED", "postgresql://invalid")


def test_import_requires_validated_snapshot_before_database_connection(tmp_path):
    path = _write_snapshot(tmp_path / "unvalidated.json", validation={"valid": False})
    with pytest.raises(ValueError, match="snapshot_must_be_validated"):
        import_snapshot(str(path), "UN_SC_CONSOLIDATED", "postgresql://invalid")


def test_import_rejects_inconsistent_entry_count_before_database_connection(tmp_path):
    path = _write_snapshot(tmp_path / "count.json", entry_count=2)
    with pytest.raises(ValueError, match="snapshot_entry_count_mismatch"):
        import_snapshot(str(path), "UN_SC_CONSOLIDATED", "postgresql://invalid")


def test_import_rejects_duplicate_publisher_record_ids_before_database_connection(tmp_path):
    path = _write_snapshot(tmp_path / "duplicates.json", entry_count=2, entries=[
        {"source_id": "QDi.001", "names": ["Example Person"]},
        {"source_id": "QDi.001", "names": ["Other Person"]},
    ])
    with pytest.raises(ValueError, match="duplicate_source_record_id"):
        import_snapshot(str(path), "UN_SC_CONSOLIDATED", "postgresql://invalid")


def test_import_rejects_non_object_metadata_before_database_connection(tmp_path):
    path = _write_snapshot(tmp_path / "metadata.json", metadata=["not", "an", "object"])
    with pytest.raises(ValueError, match="snapshot_metadata_must_be_object"):
        import_snapshot(str(path), "UN_SC_CONSOLIDATED", "postgresql://invalid")


def test_import_rejects_canada_snapshot_until_publisher_schema_is_verified(tmp_path):
    path = _write_snapshot(tmp_path / "canada.json", source="CA_AUTONOMOUS",
        validation={"valid": True, "schema_verified": False})
    with pytest.raises(ValueError, match="source_schema_not_verified"):
        import_snapshot(str(path), "CA_AUTONOMOUS", "postgresql://invalid")


def test_import_rejects_australia_snapshot_until_live_workbook_schema_is_verified(tmp_path):
    path = _write_snapshot(tmp_path / "australia.json", source="AU_CONSOLIDATED",
        schema_version="au-dfat-consolidated-xlsx-v1",
        validation={"valid": True, "schema_verified": False})
    with pytest.raises(ValueError, match="source_schema_not_verified"):
        import_snapshot(str(path), "AU_CONSOLIDATED", "postgresql://invalid")


def test_import_rejects_eu_snapshot_until_official_xsd_is_verified(tmp_path):
    path = _write_snapshot(tmp_path / "eu.json", source="EU_FINANCIAL",
        schema_version="eu-fsf-xml-v1.1",
        validation={"valid": True, "schema_verified": False})
    with pytest.raises(ValueError, match="source_schema_not_verified"):
        import_snapshot(str(path), "EU_FINANCIAL", "postgresql://invalid")
