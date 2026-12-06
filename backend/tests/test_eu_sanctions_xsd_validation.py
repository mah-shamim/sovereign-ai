import hashlib

import pytest

from app.services.official_sanctions_adapters import (
    OfficialSanctionsSourceError,
    parse_eu_financial_sanctions_xml,
)


def _schema(path, namespace, require_id=True, remote_include=False):
    if remote_include:
        body = '<xs:include schemaLocation="https://example.invalid/remote.xsd"/>'
    else:
        required = ' use="required"' if require_id else ''
        body = f"""<xs:element name="sanctionEntity" minOccurs="1" maxOccurs="unbounded">
          <xs:complexType><xs:sequence>
            <xs:any minOccurs="0" maxOccurs="unbounded" processContents="lax"/>
          </xs:sequence><xs:attribute name="logicalId" type="xs:string"{required}/>
          <xs:anyAttribute processContents="lax"/></xs:complexType>
        </xs:element>"""
    if remote_include:
        content = f'<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">{body}</xs:schema>'
    else:
        content = f"""<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema"
          targetNamespace="{namespace}" xmlns:tns="{namespace}" elementFormDefault="qualified">
          <xs:element name="export"><xs:complexType><xs:sequence>{body}</xs:sequence></xs:complexType></xs:element>
        </xs:schema>"""
    path.write_text(content, encoding="utf-8")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_eu_fsf_parser_validates_against_pinned_local_xsd(tmp_path):
    namespace = "http://eu.europa.ec/fpi/fsd/export"
    xml = tmp_path / "eu.xml"
    xml.write_text(f'<export xmlns="{namespace}"><sanctionEntity logicalId="EU-1"><nameAlias wholeName="Example"/></sanctionEntity></export>', encoding="utf-8")
    xsd = tmp_path / "eu-fsf-v1.1.xsd"
    pin = _schema(xsd, namespace)
    snapshot = parse_eu_financial_sanctions_xml(str(xml), str(xsd), pin)
    assert snapshot["validation"]["schema_verified"] is True
    assert snapshot["validation"]["schema_validation_method"] == "pinned_local_xsd"
    assert snapshot["validation"]["xsd_sha256"] == pin


def test_eu_fsf_parser_rejects_schema_invalid_xml_and_bad_pin(tmp_path):
    namespace = "http://eu.europa.ec/fpi/fsd/export"
    xml = tmp_path / "eu.xml"
    xml.write_text(f'<export xmlns="{namespace}"><sanctionEntity/></export>', encoding="utf-8")
    xsd = tmp_path / "eu-fsf-v1.1.xsd"
    pin = _schema(xsd, namespace)
    with pytest.raises(OfficialSanctionsSourceError, match="eu_xsd_validation_failed"):
        parse_eu_financial_sanctions_xml(str(xml), str(xsd), pin)
    xml.write_text(f'<export xmlns="{namespace}"><sanctionEntity logicalId="1"/></export>', encoding="utf-8")
    with pytest.raises(OfficialSanctionsSourceError, match="eu_xsd_sha256_mismatch"):
        parse_eu_financial_sanctions_xml(str(xml), str(xsd), "0" * 64)


def test_eu_fsf_parser_rejects_xsd_external_dependencies(tmp_path):
    namespace = "http://eu.europa.ec/fpi/fsd/export"
    xml = tmp_path / "eu.xml"
    xml.write_text(f'<export xmlns="{namespace}"><sanctionEntity logicalId="1"/></export>', encoding="utf-8")
    xsd = tmp_path / "external.xsd"
    pin = _schema(xsd, namespace, remote_include=True)
    with pytest.raises(OfficialSanctionsSourceError, match="eu_xsd_external_dependencies_not_supported"):
        parse_eu_financial_sanctions_xml(str(xml), str(xsd), pin)
