import pytest
from pathlib import Path
from app.services.ofac_enhanced_sanctions import (
    SanctionsImportError, iter_entries, validate_xml, write_snapshot,
)


def test_parse_enhanced_like_xml_preserves_typed_features_and_low_quality_alias(tmp_path):
    xml = tmp_path / "sample.xml"
    xml.write_text("""<?xml version="1.0"?>
    <Sanctions xmlns="https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/ENHANCED_XML" datePublished="2026-12-01">
      <Entity id="123">
        <name isLowQuality="false"><namePart>ACME HOLDINGS</namePart></name>
        <name isLowQuality="true">ACME HLDGS</name>
        <sanctionsType>Non-SDN Menu-Based</sanctionsType>
        <sanctionsList datePublished="2026-12-01">Consolidated List</sanctionsList>
        <feature featureTypeId="ISIN"><value>US0000000001</value></feature>
      </Entity>
    </Sanctions>""", encoding="utf-8")
    entries = list(iter_entries(str(xml)))
    assert len(entries) == 1
    assert entries[0]["source_id"] == "123"
    assert any(n["is_low_quality"] for n in entries[0]["names"])
    assert entries[0]["sanctions_types"] == ["Non-SDN Menu-Based"]
    assert entries[0]["sanctions_lists"] == ["Consolidated List"]
    assert "feature.value" in entries[0]["fields"]


def test_rejects_doctype_and_entities(tmp_path):
    xml = tmp_path / "unsafe.xml"
    xml.write_text('<!DOCTYPE x [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><Sanctions><Entity><name>&xxe;</name></Entity></Sanctions>')
    with pytest.raises(SanctionsImportError):
        list(iter_entries(str(xml)))


def test_schema_validation_and_atomic_snapshot(tmp_path):
    xml = tmp_path / "sample.xml"
    xsd = tmp_path / "schema.xsd"
    output = tmp_path / "out" / "snapshot.json"
    xsd.write_text("""<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">
      <xs:element name="Sanctions"><xs:complexType><xs:sequence>
        <xs:element name="Entity" maxOccurs="unbounded"><xs:complexType><xs:sequence>
          <xs:element name="name" type="xs:string"/>
        </xs:sequence><xs:attribute name="id" type="xs:string" use="required"/></xs:complexType></xs:element>
      </xs:sequence></xs:complexType></xs:element>
    </xs:schema>""", encoding="utf-8")
    xml.write_text('<Sanctions><Entity id="1"><name>Example</name></Entity></Sanctions>', encoding="utf-8")
    result = write_snapshot(str(xml), str(xsd), str(output))
    assert result["entry_count"] == 1
    assert output.exists()
    assert not output.with_suffix(".json.tmp").exists()


def test_invalid_schema_document_is_rejected(tmp_path):
    xml = tmp_path / "bad.xml"
    xsd = tmp_path / "schema.xsd"
    xml.write_text("<Sanctions><Wrong/></Sanctions>")
    xsd.write_text("""<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">
      <xs:element name="Sanctions"><xs:complexType><xs:sequence>
        <xs:element name="Entity"/>
      </xs:sequence></xs:complexType></xs:element>
    </xs:schema>""")
    with pytest.raises(SanctionsImportError, match="schema_validation"):
        validate_xml(str(xml), str(xsd))


def test_low_quality_flag_on_parent_name_is_inherited_by_nested_name_part(tmp_path):
    xml = tmp_path / "nested-low-quality.xml"
    xml.write_text("""<?xml version="1.0"?>
    <Sanctions><Entity id="nested-1">
      <name isLowQuality="true"><namePart>WEAK ALIAS</namePart></name>
      <name isLowQuality="false"><namePart>PRIMARY NAME</namePart></name>
    </Entity></Sanctions>""", encoding="utf-8")
    from app.services.ofac_enhanced_sanctions import iter_entries
    names = list(iter_entries(str(xml)))[0]["names"]
    weak = [item for item in names if item["value"] == "WEAK ALIAS"]
    primary = [item for item in names if item["value"] == "PRIMARY NAME"]
    assert weak and all(item["is_low_quality"] for item in weak)
    assert primary and not any(item["is_low_quality"] for item in primary)
