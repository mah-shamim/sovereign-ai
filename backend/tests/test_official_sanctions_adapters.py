import csv

import pytest

from app.services.official_sanctions_adapters import (
    OfficialSanctionsSourceError, parse_uk_sanctions_csv, parse_un_consolidated_xml,
)


def test_un_xml_parser_preserves_reference_regime_alias_quality_and_document_id(tmp_path):
    xml = tmp_path / "un.xml"
    xml.write_text("""<?xml version="1.0"?>
    <CONSOLIDATED_LIST dateGenerated="2026-12-01">
      <INDIVIDUALS><INDIVIDUAL>
        <DATAID>42</DATAID><FIRST_NAME>Jane</FIRST_NAME><SECOND_NAME>Example</SECOND_NAME>
        <UN_LIST_TYPE>Al-Qaida</UN_LIST_TYPE><REFERENCE_NUMBER>QDi.001</REFERENCE_NUMBER>
        <LISTED_ON>2020-01-01</LISTED_ON>
        <INDIVIDUAL_ALIAS><QUALITY>Good</QUALITY><ALIAS_NAME>Jane E</ALIAS_NAME></INDIVIDUAL_ALIAS>
        <INDIVIDUAL_ALIAS><QUALITY>Low</QUALITY><ALIAS_NAME>J E</ALIAS_NAME></INDIVIDUAL_ALIAS>
        <INDIVIDUAL_DOCUMENT><TYPE>Passport</TYPE><NUMBER>P-123</NUMBER><ISSUING_COUNTRY>BD</ISSUING_COUNTRY></INDIVIDUAL_DOCUMENT>
      </INDIVIDUAL></INDIVIDUALS>
      <ENTITIES><ENTITY><FIRST_NAME>Example Group</FIRST_NAME><REFERENCE_NUMBER>QDe.002</REFERENCE_NUMBER>
        <UN_LIST_TYPE>Al-Qaida</UN_LIST_TYPE></ENTITY></ENTITIES>
    </CONSOLIDATED_LIST>""", encoding="utf-8")
    snapshot = parse_un_consolidated_xml(str(xml))
    assert snapshot["entry_count"] == 2
    person = snapshot["entries"][0]
    assert person["source_id"] == "QDi.001"
    assert person["programme"] == "Al-Qaida"
    assert person["identifiers"][0]["value"] == "P-123"
    assert any(name["is_low_quality"] for name in person["names"])


def test_un_xml_parser_rejects_doctype(tmp_path):
    xml = tmp_path / "xxe.xml"
    xml.write_text("""<!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]>
    <CONSOLIDATED_LIST><INDIVIDUALS><INDIVIDUAL><FIRST_NAME>&e;</FIRST_NAME>
    <REFERENCE_NUMBER>QDi.1</REFERENCE_NUMBER></INDIVIDUAL></INDIVIDUALS></CONSOLIDATED_LIST>""",
    encoding="utf-8")
    with pytest.raises(OfficialSanctionsSourceError):
        parse_un_consolidated_xml(str(xml))


def test_uk_csv_parser_groups_unique_id_and_preserves_alias_quality_identifiers(tmp_path):
    path = tmp_path / "uk.csv"
    headers = [
        "Unique ID", "Name 6", "Name 1", "Name 2", "Name 3", "Name 4", "Name 5",
        "Name type", "Alias strength", "Name non-latin script", "Regime Name",
        "Individual, Entity, Ship", "Sanctions Imposed", "Last Updated",
        "Date Designated", "D.O.B", "Nationality(/ies)", "National Identifier number",
        "Passport number", "IMO number", "UN Reference Number", "Address Line 1",
        "Other Information", "UK Statement of Reasons",
    ]
    rows = [
        {"Unique ID": "JJS0001", "Name 6": "Example", "Name 1": "Jane", "Name type": "Primary Name",
         "Individual, Entity, Ship": "Individual", "Regime Name": "Global Human Rights",
         "Sanctions Imposed": "Asset freeze", "Last Updated": "2026-12-01",
         "Date Designated": "01/01/2024", "D.O.B": "01/02/1980",
         "Passport number": "P123", "Name non-latin script": "জেন"},
        {"Unique ID": "JJS0001", "Name 6": "Alias Example", "Name type": "Alias",
         "Alias strength": "Low quality", "Individual, Entity, Ship": "Individual",
         "Regime Name": "Global Human Rights", "Last Updated": "2026-12-01"},
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=headers)
        writer.writeheader()
        writer.writerows(rows)
    snapshot = parse_uk_sanctions_csv(str(path))
    assert snapshot["entry_count"] == 1
    entry = snapshot["entries"][0]
    assert entry["source_id"] == "JJS0001"
    assert entry["primary_name"] == "Jane Example"
    assert entry["identifiers"][0]["type"] == "passport"
    assert any(item["is_low_quality"] for item in entry["names"])
    assert entry["effective_from"] == "2024-01-01"


def test_uk_csv_parser_rejects_unexpected_header(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("id,name\n1,test\n", encoding="utf-8")
    with pytest.raises(OfficialSanctionsSourceError, match="uk_csv_required_columns_missing"):
        parse_uk_sanctions_csv(str(path))


from app.services.official_sanctions_adapters import parse_ofac_sdn_xml, parse_canada_sanctions_xml


def test_ofac_sdn_xml_parser_preserves_program_alias_identifier_and_entity_type(tmp_path):
    path = tmp_path / "sdn.xml"
    path.write_text("""<sdnList><sdnEntry><uid>123</uid><firstName>Jane</firstName>
    <lastName>Doe</lastName><sdnType>Individual</sdnType><program>TEST</program>
    <akaList><aka><lastName>J Doe</lastName></aka></akaList>
    <idList><id><idType>Passport</idType><idNumber>P-123</idNumber><idCountry>BD</idCountry></id></idList>
    </sdnEntry></sdnList>""", encoding="utf-8")
    snapshot = parse_ofac_sdn_xml(str(path))
    item = snapshot["entries"][0]
    assert snapshot["source"] == "OFAC_SDN"
    assert item["source_id"] == "123" and item["entity_type"] == "person"
    assert item["programme"] == "TEST"
    assert any(alias["value"] == "J Doe" for alias in item["names"])
    assert item["identifiers"][0]["value"] == "P-123"


def test_canada_xml_parser_preserves_designation_and_rejects_unknown_schema(tmp_path):
    path = tmp_path / "canada.xml"
    path.write_text("""<SanctionsList><Record><UniqueId>CA-1</UniqueId>
    <Name>Example Organization</Name><Type>Entity</Type><Regulation>SEMA</Regulation>
    <Alias>Example Org</Alias></Record></SanctionsList>""", encoding="utf-8")
    snapshot = parse_canada_sanctions_xml(str(path))
    item = snapshot["entries"][0]
    assert item["source_id"] == "CA-1" and item["entity_type"] == "organization"
    assert item["programme"] == "SEMA"
    assert any(alias["value"] == "Example Org" for alias in item["names"])
    bad = tmp_path / "bad.xml"
    bad.write_text("<html><body>not sanctions</body></html>", encoding="utf-8")
    with pytest.raises(OfficialSanctionsSourceError, match="unexpected_canada_xml_root"):
        parse_canada_sanctions_xml(str(bad))


from app.services.official_sanctions_adapters import parse_australia_sanctions_xlsx


def test_australia_xlsx_parser_groups_aliases_and_preserves_sanctions_measures(tmp_path):
    from openpyxl import Workbook
    path = tmp_path / "au.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Consolidated List"
    sheet.append(["Reference", "Type", "Name of Individual or Entity", "Name Type", "Alias Strength",
                  "Date of Birth", "Place of Birth", "Citizenship", "Address", "Additional Information",
                  "Listing Information", "IMO Number", "Committees", "Control Date",
                  "Instrument of Designation", "Targeted Financial Sanction", "Travel Ban",
                  "Arms Embargo", "Maritime Restriction"])
    sheet.append(["1000", "Person", "Jane Example", "Primary Name", "", "1980-01-02", "Dhaka",
                  "Bangladesh", "Dhaka", "Additional", "Listing", "", "UNSC", "2026-11-27",
                  "Instrument A", "TRUE", "TRUE", "FALSE", "FALSE"])
    sheet.append(["1000a", "Person", "J Example", "Alias", "Weak", "", "", "", "", "", "", "",
                  "UNSC", "2026-11-27", "", "TRUE", "TRUE", "FALSE", "FALSE"])
    workbook.save(path)
    snapshot = parse_australia_sanctions_xlsx(str(path))
    entry = snapshot["entries"][0]
    assert snapshot["source"] == "AU_CONSOLIDATED"
    assert entry["source_id"] == "1000"
    assert entry["primary_name"] == "Jane Example"
    assert any(name["value"] == "J Example" and name["is_low_quality"] for name in entry["names"])
    assert "targeted_financial_sanction" in entry["measures"]
    assert entry["fields"]["instrument_of_designation"] == "Instrument A"
    assert snapshot["validation"]["schema_verified"] is False


def test_australia_xlsx_parser_fails_closed_on_unknown_headers(tmp_path):
    from openpyxl import Workbook
    path = tmp_path / "bad.xlsx"
    workbook = Workbook()
    workbook.active.append(["id", "name"])
    workbook.active.append(["1", "not a sanctions record"])
    workbook.save(path)
    with pytest.raises(OfficialSanctionsSourceError, match="au_xlsx_required_columns_missing"):
        parse_australia_sanctions_xlsx(str(path))


from app.services.official_sanctions_adapters import parse_eu_financial_sanctions_xml


def test_eu_fsf_parser_preserves_names_legal_basis_identifiers_and_birth_data(tmp_path):
    path = tmp_path / "eu.xml"
    path.write_text("""<?xml version="1.0" encoding="UTF-8"?>
    <export xmlns="http://eu.europa.ec/fpi/fsd/export"
      generationDate="2026-12-01T10:00:00+01:00" globalFileId="12345">
      <sanctionEntity designationDetails="" unitedNationId="UN-42"
        euReferenceNumber="EU.27.28" logicalId="13" designationDate="2003-07-08">
        <remark>UNSC RESOLUTION 1483</remark>
        <regulation regulationType="regulation" organisationType="commission"
          publicationDate="2003-07-08" entryIntoForceDate="2003-07-07"
          numberTitle="1210/2003 (OJ L169)" programme="IRQ" logicalId="348">
          <publicationUrl>https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32003R1210</publicationUrl>
        </regulation>
        <subjectType code="person" classificationCode="P"/>
        <nameAlias firstName="Jane" middleName="A" lastName="Example"
          wholeName="Jane A Example" gender="F" strong="true" nameLanguage="EN"/>
        <nameAlias firstName="" middleName="" lastName="" wholeName="J Example"
          strong="false" nameLanguage="EN"/>
        <birthdate circa="false" calendarType="GREGORIAN" city="Dhaka"
          countryIso2Code="BD" birthdate="1980-01-02" year="1980" monthOfYear="1" dayOfMonth="2"/>
        <citizenship countryIso2Code="BD" countryDescription="BANGLADESH"/>
        <identification number="P123" identificationTypeCode="passport"
          identificationTypeDescription="Passport" countryIso2Code="BD" knownFalse="false"/>
        <address street="Main Road" city="Dhaka" zipCode="1205" countryIso2Code="BD"/>
      </sanctionEntity>
    </export>""", encoding="utf-8")
    snapshot = parse_eu_financial_sanctions_xml(str(path))
    item = snapshot["entries"][0]
    assert snapshot["source"] == "EU_FINANCIAL"
    assert snapshot["validation"]["global_file_id"] == "12345"
    assert item["source_id"] == "13" and item["eu_reference_number"] == "EU.27.28"
    assert item["entity_type"] == "person" and item["primary_name"] == "Jane A Example"
    assert any(n["value"] == "J Example" and n["is_low_quality"] for n in item["names"])
    assert item["identifiers"][0]["value"] == "P123"
    assert item["legal_basis"][0]["programme"] == "IRQ"
    assert item["fields"]["birth_dates"][0]["birthdate"] == "1980-01-02"
    assert item["measures"] == ["asset_freeze"]
    assert snapshot["validation"]["schema_verified"] is False


def test_eu_fsf_parser_rejects_wrong_namespace_and_duplicate_ids(tmp_path):
    wrong = tmp_path / "wrong.xml"
    wrong.write_text('<export xmlns="urn:not-eu"><sanctionEntity logicalId="1"/></export>', encoding="utf-8")
    with pytest.raises(OfficialSanctionsSourceError, match="unexpected_eu_xml_root_or_namespace"):
        parse_eu_financial_sanctions_xml(str(wrong))
    duplicate = tmp_path / "duplicate.xml"
    duplicate.write_text("""<export xmlns="http://eu.europa.ec/fpi/fsd/export">
      <sanctionEntity logicalId="1"><nameAlias wholeName="A"/></sanctionEntity>
      <sanctionEntity logicalId="1"><nameAlias wholeName="B"/></sanctionEntity>
    </export>""", encoding="utf-8")
    with pytest.raises(OfficialSanctionsSourceError, match="duplicate_eu_record_identifier"):
        parse_eu_financial_sanctions_xml(str(duplicate))


def _au_minimal_workbook(path, rows, headers=None):
    from openpyxl import Workbook
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(headers or ["Reference", "Type", "Name of Individual or Entity",
                             "Name Type", "Alias Strength", "Targeted Financial Sanction"])
    for row in rows:
        sheet.append(row)
    workbook.save(path)


def test_australia_xlsx_rejects_zip_bomb_compression_ratio(tmp_path):
    import zipfile
    path = tmp_path / "compressed.xlsx"
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("xl/workbook.xml", "<workbook/>")
        archive.writestr("xl/large.xml", "0" * 500_000)
    with pytest.raises(OfficialSanctionsSourceError, match="au_xlsx_compression_ratio_exceeded"):
        parse_australia_sanctions_xlsx(str(path))


def test_australia_xlsx_rejects_duplicate_headers(tmp_path):
    path = tmp_path / "duplicate-headers.xlsx"
    _au_minimal_workbook(path, [["1000", "Person", "Jane Example", "Primary Name", "", "TRUE"]],
                         ["Reference", "reference", "Type", "Name of Individual or Entity",
                          "Name Type", "Alias Strength", "Targeted Financial Sanction"])
    with pytest.raises(OfficialSanctionsSourceError, match="au_xlsx_duplicate_columns"):
        parse_australia_sanctions_xlsx(str(path))


def test_australia_xlsx_rejects_malformed_alias_reference_and_type_conflict(tmp_path):
    malformed = tmp_path / "malformed-alias.xlsx"
    _au_minimal_workbook(malformed, [
        ["1000", "Person", "Jane Example", "Primary Name", "", "TRUE"],
        ["bad-ref", "Person", "J Example", "Alias", "Weak", "TRUE"],
    ])
    with pytest.raises(OfficialSanctionsSourceError, match="au_xlsx_invalid_alias_reference"):
        parse_australia_sanctions_xlsx(str(malformed))

    conflict = tmp_path / "type-conflict.xlsx"
    _au_minimal_workbook(conflict, [
        ["1000", "Person", "Jane Example", "Primary Name", "", "TRUE"],
        ["1000a", "Entity", "Jane Group", "Alias", "Weak", "TRUE"],
    ])
    with pytest.raises(OfficialSanctionsSourceError, match="au_xlsx_entity_type_conflict"):
        parse_australia_sanctions_xlsx(str(conflict))


def test_australia_xlsx_rejects_unknown_boolean_values(tmp_path):
    path = tmp_path / "invalid-boolean.xlsx"
    _au_minimal_workbook(path, [["1000", "Person", "Jane Example", "Primary Name", "", "MAYBE"]])
    with pytest.raises(OfficialSanctionsSourceError, match="au_xlsx_invalid_boolean"):
        parse_australia_sanctions_xlsx(str(path))


def test_official_snapshot_records_retrieval_provenance(tmp_path, monkeypatch):
    from contextlib import contextmanager
    import json
    import hashlib
    import httpx
    import app.services.official_sanctions_adapters as adapters

    payload = b"fixture-publisher-payload"

    class FakeResponse:
        url = httpx.URL("https://www.dfat.gov.au/fixture.xlsx")
        headers = {
            "content-type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "content-length": str(len(payload)),
            "etag": '"fixture-etag"',
            "last-modified": "Sun, 06 Dec 2026 08:00:00 GMT",
        }

        def raise_for_status(self):
            return None

        def iter_bytes(self, chunk_size):
            yield payload

    @contextmanager
    def fake_stream(*args, **kwargs):
        yield FakeResponse()

    monkeypatch.setattr(adapters.httpx, "stream", fake_stream)
    monkeypatch.setattr(adapters, "parse_australia_sanctions_xlsx", lambda path: {
        "metadata": {}, "validation": {"valid": True, "schema_verified": False},
        "entry_count": 1, "entries": [{"source_id": "1000"}],
    })

    output = tmp_path / "au-snapshot.json"
    result = adapters.fetch_official_snapshot("AU_CONSOLIDATED", str(output))
    snapshot = json.loads(output.read_text(encoding="utf-8"))

    assert result["payload_sha256"] == hashlib.sha256(payload).hexdigest()
    assert snapshot["metadata"]["payload_sha256"] == result["payload_sha256"]
    retrieval = snapshot["metadata"]["retrieval"]
    assert retrieval["requested_url"] == adapters.AU_XLSX_URL
    assert retrieval["final_url"] == "https://www.dfat.gov.au/fixture.xlsx"
    assert retrieval["content_type"].startswith("application/vnd.openxmlformats")
    assert retrieval["content_length_header"] == str(len(payload))
    assert retrieval["etag"] == '"fixture-etag"'
    assert retrieval["last_modified"] == "Sun, 06 Dec 2026 08:00:00 GMT"
    assert retrieval["payload_size_bytes"] == len(payload)
    assert retrieval["downloaded_at"].endswith("+00:00")
    assert snapshot["validation"]["schema_verified"] is False
