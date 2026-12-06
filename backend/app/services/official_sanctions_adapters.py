"""Fixed-endpoint official sanctions adapters for UN XML and UK Sanctions List CSV.

These parsers preserve raw publisher records and do not infer legal consequences.
"""
from __future__ import annotations

import csv
import hashlib
import hmac
import json
import zipfile
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import httpx
from lxml import etree

UN_XML_URL = "https://scsanctions.un.org/resources/xml/en/consolidated.xml"
OFAC_SDN_XML_URL = "https://www.treasury.gov/ofac/downloads/sdn.xml"
CA_SANCTIONS_XML_URL = "https://international.gc.ca/world-monde/assets/office_docs/international_relations-relations_internationales/sanctions/sema-lmes.xml"
EU_FINANCIAL_XML_URL = "https://webgate.ec.europa.eu/fsd/fsf/public/files/xmlFullSanctionsList_1_1/content"
UK_CSV_URL = "https://sanctionslist.fcdo.gov.uk/docs/UK-Sanctions-List.csv"
MAX_SOURCE_BYTES = 40 * 1024 * 1024
TIMEOUT = httpx.Timeout(45.0, connect=10.0)
ALLOWED_HOSTS = {"scsanctions.un.org", "sanctionslist.fcdo.gov.uk", "www.treasury.gov", "treasury.gov", "international.gc.ca", "www.dfat.gov.au", "webgate.ec.europa.eu"}


class OfficialSanctionsSourceError(ValueError):
    pass


def _local(node) -> str:
    return etree.QName(node).localname


def _text(node) -> str:
    return " ".join(" ".join(node.itertext()).split()) if node is not None else ""


def _children(node, name: str) -> list:
    return [child for child in node if isinstance(child.tag, str) and _local(child).casefold() == name.casefold()]


def _first(node, names: Iterable[str]) -> str:
    for name in names:
        found = next((child for child in node.iter() if child is not node and _local(child).casefold() == name.casefold()), None)
        value = _text(found)
        if value:
            return value
    return ""


def _xml_value(node) -> dict:
    result = {}
    if node.attrib:
        result["@attributes"] = dict(node.attrib)
    for child in node:
        if not isinstance(child.tag, str):
            continue
        key = _local(child)
        value = _xml_value(child) if len(child) or child.attrib else _text(child)
        if key in result:
            if not isinstance(result[key], list):
                result[key] = [result[key]]
            result[key].append(value)
        else:
            result[key] = value
    text_value = (node.text or "").strip()
    if text_value:
        result["#text"] = text_value
    return result or _text(node)


def _safe_xml(path: str):
    source = Path(path)
    if source.stat().st_size <= 0 or source.stat().st_size > MAX_SOURCE_BYTES:
        raise OfficialSanctionsSourceError("xml_size_invalid")
    parser = etree.XMLParser(resolve_entities=False, load_dtd=False, no_network=True,
                             huge_tree=False, remove_comments=True, recover=False)
    try:
        tree = etree.parse(str(source), parser)
    except (OSError, etree.XMLSyntaxError) as exc:
        raise OfficialSanctionsSourceError("invalid_or_unsafe_xml") from exc
    if tree.docinfo.doctype:
        raise OfficialSanctionsSourceError("doctype_not_permitted")
    return tree


def parse_un_consolidated_xml(path: str) -> dict:
    tree = _safe_xml(path)
    root = tree.getroot()
    if _local(root).casefold() != "consolidated_list":
        raise OfficialSanctionsSourceError("unexpected_un_xml_root")
    entries = []
    for section in root:
        section_name = _local(section).upper()
        if section_name not in {"INDIVIDUALS", "ENTITIES"}:
            continue
        is_person = section_name == "INDIVIDUALS"
        for node in section:
            record_id = _first(node, ["REFERENCE_NUMBER", "REFERENCE_NUMBER"])
            if not record_id:
                continue
            parts = [_first(node, [key]) for key in ("FIRST_NAME", "SECOND_NAME", "THIRD_NAME", "FOURTH_NAME")]
            primary_name = " ".join(part for part in parts if part).strip()
            if not primary_name:
                primary_name = _first(node, ["NAME", "ENTITY_NAME"])
            if not primary_name:
                continue
            names = [{"value": primary_name, "type": "primary", "is_low_quality": False}]
            alias_tag = "INDIVIDUAL_ALIAS" if is_person else "ENTITY_ALIAS"
            for alias in _children(node, alias_tag):
                alias_name = _first(alias, ["ALIAS_NAME", "NAME"])
                if not alias_name:
                    continue
                quality = _first(alias, ["QUALITY"]).casefold()
                names.append({"value": alias_name, "type": "alias",
                              "is_low_quality": quality in {"low", "low quality"}})
            original = _first(node, ["NAME_ORIGINAL_SCRIPT"])
            if original:
                names.append({"value": original, "type": "original_script", "is_low_quality": False})
            identifiers = []
            for doc in [child for child in node.iter() if _local(child).upper() in {"INDIVIDUAL_DOCUMENT", "ENTITY_DOCUMENT"}]:
                value = _first(doc, ["NUMBER", "DOCUMENT_NUMBER"])
                if value:
                    identifiers.append({"type": _first(doc, ["TYPE"]) or "document",
                                        "value": value, "issuing_country": _first(doc, ["ISSUING_COUNTRY"])})
            reference = _first(node, ["REFERENCE_NUMBER"])
            list_type = _first(node, ["UN_LIST_TYPE"])
            entries.append({
                "source_id": reference, "entity_type": "person" if is_person else "organization",
                "names": names, "identifiers": identifiers, "jurisdiction": "UN",
                "list_id": list_type or reference, "programme": list_type,
                "effective_from": _first(node, ["LISTED_ON"]),
                "measures": [], "legal_basis": [],
                "fields": {
                    "nationalities": [_text(v) for v in node.iter() if _local(v).upper() == "VALUE"
                                      and any(_local(a).upper() == "NATIONALITY" for a in v.iterancestors())],
                    "comments": [_text(v) for v in node if _local(v).upper().startswith("COMMENTS") and _text(v)],
                },
                "payload": _xml_value(node),
            })
    if not entries:
        raise OfficialSanctionsSourceError("no_un_designations_found")
    generated = root.get("dateGenerated") or root.get("dategenerated") or ""
    return {
        "schema_version": "un-consolidated-xml-v1", "source": "UN_SC_CONSOLIDATED",
        "validation": {"valid": True, "method": "secure_xml_structural_validation",
                       "root_element": _local(root), "data_as_of": generated},
        "metadata": {"source_url": UN_XML_URL, "source_updated_at": generated},
        "entry_count": len(entries), "entries": entries,
    }


UK_FIELDS = {
    "Unique ID", "Name 6", "Name 1", "Name type", "Individual, Entity, Ship",
    "Regime Name", "Sanctions Imposed", "Last Updated",
}


def _split_values(value: str) -> list[str]:
    return [part.strip() for part in value.replace("\r", "\n").replace(";", "\n").split("\n") if part.strip()]


def _uk_date(value: str) -> str | None:
    value = (value or "").strip()
    if not value:
        return None
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            pass
    return None


def parse_uk_sanctions_csv(path: str) -> dict:
    source = Path(path)
    if source.stat().st_size <= 0 or source.stat().st_size > MAX_SOURCE_BYTES:
        raise OfficialSanctionsSourceError("csv_size_invalid")
    try:
        with source.open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            headers = set(reader.fieldnames or [])
            if not UK_FIELDS.issubset(headers):
                raise OfficialSanctionsSourceError("uk_csv_required_columns_missing")
            grouped: OrderedDict[str, list[dict]] = OrderedDict()
            for row in reader:
                unique_id = (row.get("Unique ID") or "").strip()
                if unique_id:
                    grouped.setdefault(unique_id, []).append({k: (v or "").strip() for k, v in row.items()})
    except UnicodeDecodeError as exc:
        raise OfficialSanctionsSourceError("uk_csv_encoding_invalid") from exc
    if not grouped:
        raise OfficialSanctionsSourceError("uk_csv_has_no_designations")

    entries = []
    last_updated = []
    for unique_id, rows in grouped.items():
        names, identifiers, regimes, measures = [], [], [], []
        primary_name = ""
        entity_label = rows[0].get("Individual, Entity, Ship", "").casefold()
        entity_type = "person" if "individual" in entity_label else "vessel" if "ship" in entity_label else "organization"
        for row in rows:
            name_parts = [row.get(f"Name {i}", "") for i in range(1, 7)]
            display_name = " ".join(part for part in name_parts if part).strip()
            name_type = row.get("Name type", "").strip() or "alias"
            alias_strength = row.get("Alias strength", "").casefold()
            low_quality = alias_strength in {"low quality", "low", "weak"}
            if display_name:
                if name_type.casefold() == "primary name" and not primary_name:
                    primary_name = display_name
                item = {"value": display_name, "type": name_type,
                        "is_low_quality": low_quality}
                if not any(n["value"] == display_name and n["type"] == name_type for n in names):
                    names.append(item)
            original_script = row.get("Name non-latin script", "").strip()
            if original_script and not any(n["value"] == original_script for n in names):
                names.append({"value": original_script, "type": "original_script", "is_low_quality": False})
            for column, kind in (
                ("National Identifier number", "national_identifier"),
                ("Passport number", "passport"), ("IMO number", "IMO"),
                ("UN Reference Number", "UN_reference"),
            ):
                value = row.get(column, "").strip()
                if value and not any(i["type"] == kind and i["value"] == value for i in identifiers):
                    identifiers.append({"type": kind, "value": value, "issuing_country": ""})
            regimes.extend(_split_values(row.get("Regime Name", "")))
            measures.extend(_split_values(row.get("Sanctions Imposed", "")))
            if row.get("Last Updated"):
                last_updated.append(row["Last Updated"])
        if not primary_name:
            primary_name = next((n["value"] for n in names if n["value"]), "")
        if not primary_name:
            continue
        entries.append({
            "source_id": unique_id, "primary_name": primary_name, "entity_type": entity_type, "names": names,
            "identifiers": identifiers, "jurisdiction": "UK", "list_id": unique_id,
            "programme": "; ".join(dict.fromkeys(regimes)),
            "measures": list(dict.fromkeys(measures)),
            "effective_from": next((_uk_date(row.get("Date Designated", "")) for row in rows
                                    if _uk_date(row.get("Date Designated", ""))), None),
            "fields": {
                "dates_of_birth": list(dict.fromkeys(row.get("D.O.B", "") for row in rows if row.get("D.O.B"))),
                "nationalities": list(dict.fromkeys(row.get("Nationality(/ies)", "") for row in rows if row.get("Nationality(/ies)"))),
                "addresses": [row.get("Address Line 1", "") for row in rows if row.get("Address Line 1")],
                "other_information": list(dict.fromkeys(row.get("Other Information", "") for row in rows if row.get("Other Information"))),
                "statement_of_reasons": list(dict.fromkeys(row.get("UK Statement of Reasons", "") for row in rows if row.get("UK Statement of Reasons"))),
            },
            "payload": {"rows": rows},
        })
    if not entries:
        raise OfficialSanctionsSourceError("uk_csv_no_usable_records")
    as_of = max(last_updated) if last_updated else ""
    return {
        "schema_version": "uk-sanctions-csv-v1", "source": "UK_SANCTIONS",
        "validation": {"valid": True, "method": "publisher_csv_header_validation",
                       "data_as_of": as_of},
        "metadata": {"source_url": UK_CSV_URL, "source_updated_at": as_of},
        "entry_count": len(entries), "entries": entries,
    }



def _descendant_text(node, *names: str) -> str:
    wanted = {name.casefold() for name in names}
    for child in node.iter():
        if child is not node and _local(child).casefold() in wanted:
            value = _text(child)
            if value:
                return value
    return ""


def parse_ofac_sdn_xml(path: str) -> dict:
    tree = _safe_xml(path)
    root = tree.getroot()
    if _local(root).casefold() not in {"sdnlist", "sdn_list"}:
        raise OfficialSanctionsSourceError("unexpected_ofac_sdn_xml_root")
    entries = []
    for node in root.iter():
        if _local(node).casefold() != "sdnentry":
            continue
        uid = _descendant_text(node, "uid")
        first = _descendant_text(node, "firstName", "first_name")
        last = _descendant_text(node, "lastName", "last_name")
        name = " ".join(part for part in (first, last) if part).strip() or _descendant_text(node, "name")
        if not uid or not name:
            continue
        raw_type = _descendant_text(node, "sdnType", "type").casefold()
        entity_type = "vessel" if "vessel" in raw_type else "aircraft" if "aircraft" in raw_type else "person" if "individual" in raw_type else "organization"
        names = [{"value": name, "type": "primary", "is_low_quality": False}]
        identifiers, programs = [], []
        for child in node.iter():
            tag, value = _local(child).casefold(), _text(child)
            if tag in {"aka", "aka_name"}:
                alias = _descendant_text(child, "lastName", "last_name", "firstName", "first_name", "name")
                if alias and not any(item["value"] == alias for item in names):
                    names.append({"value": alias, "type": "alias", "is_low_quality": False})
            elif tag == "id":
                id_number = _descendant_text(child, "idNumber", "id_number")
                if id_number:
                    identifiers.append({"type": _descendant_text(child, "idType", "id_type") or "document", "value": id_number, "issuing_country": _descendant_text(child, "idCountry", "id_country")})
            elif tag == "program" and value:
                programs.append(value)
        entries.append({"source_id": uid, "primary_name": name, "entity_type": entity_type,
            "names": names, "identifiers": identifiers, "jurisdiction": "US", "list_id": "SDN",
            "programme": "; ".join(dict.fromkeys(programs)),
            "measures": ["SDN designation; verify applicable OFAC program and law"],
            "effective_from": None, "fields": {"sdn_type": raw_type}, "payload": _xml_value(node)})
    if not entries:
        raise OfficialSanctionsSourceError("no_ofac_sdn_designations_found")
    return {"schema_version": "ofac-sdn-xml-v1", "source": "OFAC_SDN",
        "validation": {"valid": True, "method": "secure_xml_structural_validation", "root_element": _local(root)},
        "metadata": {"source_url": OFAC_SDN_XML_URL}, "entry_count": len(entries), "entries": entries}


def parse_canada_sanctions_xml(path: str) -> dict:
    tree = _safe_xml(path)
    root = tree.getroot()
    if _local(root).casefold() not in {"sanctionslist", "sanctions_list", "consolidatedlist", "consolidated_list", "sema"}:
        raise OfficialSanctionsSourceError("unexpected_canada_xml_root")
    entries = []
    record_tags = {"record", "entity", "individual", "listedperson", "listedentity", "designation"}
    for node in root.iter():
        if node is root or _local(node).casefold() not in record_tags:
            continue
        source_id = _descendant_text(node, "id", "uniqueid", "unique_id", "reference", "referencenumber")
        name = _descendant_text(node, "name", "fullname", "full_name", "entityname", "individualname")
        if not source_id or not name:
            continue
        type_hint = _descendant_text(node, "type", "entitytype", "entity_type").casefold()
        entity_type = "person" if any(x in type_hint for x in ("individual", "person")) else "organization"
        names = [{"value": name, "type": "primary", "is_low_quality": False}]
        for child in node.iter():
            if child is not node and _local(child).casefold() in {"alias", "aka", "alternatename"}:
                alias = _text(child)
                if alias and alias != name:
                    names.append({"value": alias, "type": "alias", "is_low_quality": False})
        entries.append({"source_id": source_id, "primary_name": name, "entity_type": entity_type,
            "names": names, "identifiers": [], "jurisdiction": "CA", "list_id": "CA_AUTONOMOUS",
            "programme": _descendant_text(node, "regulation", "program", "regime"), "measures": [],
            "effective_from": None, "fields": {"note": "Administrative reference; verify underlying Canadian regulation."},
            "payload": _xml_value(node)})
    if not entries:
        raise OfficialSanctionsSourceError("no_canada_designations_found_or_schema_unrecognized")
    return {"schema_version": "canada-autonomous-xml-v1", "source": "CA_AUTONOMOUS",
        "validation": {"valid": True, "method": "secure_xml_structural_validation", "root_element": _local(root), "schema_verified": False},
        "metadata": {"source_url": CA_SANCTIONS_XML_URL}, "entry_count": len(entries), "entries": entries}



# DFAT's published workbook is documented by the publisher's column guide.
# Keep the exact source row and only activate after the live workbook header is verified.
AU_XLSX_URL = "https://www.dfat.gov.au/sites/default/files/Australian_Sanctions_Consolidated_List.xlsx"
AU_SOURCE_PAGE = "https://www.dfat.gov.au/international-relations/security/sanctions/consolidated-list"
MAX_XLSX_ROWS = 500_000
AU_REQUIRED_COLUMNS = {
    "reference", "type", "name of individual or entity", "name type", "alias strength"
}


def _cell_value(value):
    if value is None:
        return ""
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value).strip()


def _truthy_cell(value):
    return str(value or "").strip().casefold() in {"true", "yes", "y", "1"}


def _validate_au_xlsx_container(path: str) -> None:
    """Reject malformed or resource-exhausting XLSX ZIP containers before parsing."""
    try:
        with zipfile.ZipFile(path) as archive:
            members = archive.infolist()
            if not members or len(members) > 10_000:
                raise OfficialSanctionsSourceError("au_xlsx_archive_member_count_invalid")
            names = {item.filename for item in members}
            if "[Content_Types].xml" not in names or "xl/workbook.xml" not in names:
                raise OfficialSanctionsSourceError("au_xlsx_archive_structure_invalid")
            total_uncompressed = 0
            for item in members:
                if item.flag_bits & 0x1:
                    raise OfficialSanctionsSourceError("au_xlsx_encrypted_member_not_supported")
                total_uncompressed += item.file_size
                if total_uncompressed > 200 * 1024 * 1024:
                    raise OfficialSanctionsSourceError("au_xlsx_uncompressed_size_limit_exceeded")
                if item.file_size and (item.compress_size == 0 or
                                       item.file_size / item.compress_size > 200):
                    raise OfficialSanctionsSourceError("au_xlsx_compression_ratio_exceeded")
    except OfficialSanctionsSourceError:
        raise
    except (OSError, zipfile.BadZipFile, ValueError) as exc:
        raise OfficialSanctionsSourceError("au_xlsx_invalid_or_unsupported") from exc


def _au_boolean_cell(value: str, column: str) -> bool:
    normalized = str(value or "").strip().casefold()
    if not normalized:
        return False
    if normalized in {"true", "yes", "y", "1"}:
        return True
    if normalized in {"false", "no", "n", "0"}:
        return False
    raise OfficialSanctionsSourceError(f"au_xlsx_invalid_boolean:{column}")


def parse_australia_sanctions_xlsx(path: str) -> dict:
    """Parse the DFAT XLSX using the documented Consolidated List columns.

    The workbook header is checked at runtime; unknown layouts fail closed.
    A successful fixture parse is not proof of current live-publisher compatibility.
    """
    from openpyxl import load_workbook
    from openpyxl.utils.exceptions import InvalidFileException
    import re

    source = Path(path)
    if source.stat().st_size <= 0 or source.stat().st_size > MAX_SOURCE_BYTES:
        raise OfficialSanctionsSourceError("au_xlsx_size_invalid")
    _validate_au_xlsx_container(str(source))
    try:
        workbook = load_workbook(filename=str(source), read_only=True, data_only=True,
                                 keep_links=False)
    except (OSError, InvalidFileException, ValueError) as exc:
        raise OfficialSanctionsSourceError("au_xlsx_invalid_or_unsupported") from exc

    try:
        worksheet = next((sheet for sheet in workbook.worksheets if sheet.sheet_state == "visible"), None)
        if worksheet is None:
            raise OfficialSanctionsSourceError("au_xlsx_no_visible_worksheet")
        header_row = None
        headers = None
        for row_number, values in enumerate(worksheet.iter_rows(min_row=1, max_row=20, values_only=True), 1):
            normalized = [str(value or "").strip().casefold() for value in values]
            if AU_REQUIRED_COLUMNS.issubset(set(normalized)):
                header_row = row_number
                headers = normalized
                break
        if header_row is None:
            raise OfficialSanctionsSourceError("au_xlsx_required_columns_missing")
        nonempty_headers = [name for name in headers if name]
        if len(nonempty_headers) != len(set(nonempty_headers)):
            raise OfficialSanctionsSourceError("au_xlsx_duplicate_columns")
        indexes = {name: index for index, name in enumerate(headers) if name}
        grouped = OrderedDict()
        raw_row_count = 0
        control_dates = []

        for values in worksheet.iter_rows(min_row=header_row + 1, values_only=True):
            if not any(value is not None and str(value).strip() for value in values):
                continue
            raw_row_count += 1
            if raw_row_count > MAX_XLSX_ROWS:
                raise OfficialSanctionsSourceError("au_xlsx_row_limit_exceeded")
            row = {name: _cell_value(values[index] if index < len(values) else None)
                   for name, index in indexes.items()}
            reference = row.get("reference", "").strip()
            display_name = row.get("name of individual or entity", "").strip()
            if not reference or not display_name:
                continue
            name_type = row.get("name type", "").strip().casefold()
            if name_type in {"primary name", "primary"}:
                if not re.fullmatch(r"\d+", reference):
                    raise OfficialSanctionsSourceError("au_xlsx_invalid_primary_reference")
                parent_ref = reference
            elif name_type == "alias":
                match = re.fullmatch(r"(\d+)([a-z]+)", reference, flags=re.IGNORECASE)
                if not match:
                    raise OfficialSanctionsSourceError("au_xlsx_invalid_alias_reference")
                parent_ref = match.group(1)
            elif name_type in {"original script", "original_script"}:
                match = re.fullmatch(r"(\d+)([a-z]*)", reference, flags=re.IGNORECASE)
                if not match:
                    raise OfficialSanctionsSourceError("au_xlsx_invalid_original_script_reference")
                parent_ref = match.group(1)
            else:
                raise OfficialSanctionsSourceError("au_xlsx_unknown_name_type")
            entry = grouped.setdefault(parent_ref, {
                "source_id": parent_ref, "primary_name": "", "entity_type": "other",
                "names": [], "identifiers": [], "jurisdiction": "AU", "list_id": "AU_CONSOLIDATED",
                "programme": "", "measures": [], "effective_from": None,
                "fields": {"addresses": [], "dates_of_birth": [], "places_of_birth": [],
                           "citizenships": [], "additional_information": [], "listing_information": [],
                           "committees": [], "instrument_of_designation": "", "control_date": "",
                           "reference_numbers": []},
                "payload": {"source_rows": []},
            })
            type_value = row.get("type", "").strip().casefold()
            normalized_type = {"person": "person", "individual": "person",
                               "entity": "organization", "vessel": "vessel"}.get(type_value)
            if normalized_type is None:
                raise OfficialSanctionsSourceError("au_xlsx_unknown_entity_type")
            if entry["entity_type"] not in {"other", normalized_type}:
                raise OfficialSanctionsSourceError("au_xlsx_entity_type_conflict")
            entry["entity_type"] = normalized_type
            if name_type in {"primary name", "primary"} or not entry["primary_name"]:
                if name_type in {"primary name", "primary"}:
                    entry["primary_name"] = display_name
                elif not entry["primary_name"] and name_type != "alias":
                    entry["primary_name"] = display_name
            alias_strength = row.get("alias strength", "").strip().casefold()
            name_kind = "original_script" if "original" in name_type else "primary" if name_type in {"primary name", "primary"} else "alias"
            name_item = {"value": display_name, "type": name_kind,
                         "is_low_quality": name_kind == "alias" and alias_strength in {"weak", "low", "weak alias"}}
            if not any(item["value"] == display_name and item["type"] == name_kind for item in entry["names"]):
                entry["names"].append(name_item)
            for column, target in (("date of birth", "dates_of_birth"),
                                   ("place of birth", "places_of_birth"),
                                   ("citizenship", "citizenships"),
                                   ("address", "addresses"),
                                   ("additional information", "additional_information"),
                                   ("listing information", "listing_information"),
                                   ("committees", "committees")):
                value = row.get(column, "").strip()
                if value and value not in entry["fields"][target]:
                    entry["fields"][target].append(value)
            imo = row.get("imo number", "").strip()
            if imo and not any(item["type"] == "IMO" and item["value"] == imo for item in entry["identifiers"]):
                entry["identifiers"].append({"type": "IMO", "value": imo, "issuing_country": ""})
            for column, measure in (("targeted financial sanction", "targeted_financial_sanction"),
                                    ("travel ban", "travel_ban"), ("arms embargo", "arms_embargo"),
                                    ("maritime restriction", "maritime_restriction")):
                if _au_boolean_cell(row.get(column), column):
                    if measure not in entry["measures"]:
                        entry["measures"].append(measure)
            control_date = row.get("control date", "").strip()
            if control_date:
                control_dates.append(control_date)
                entry["fields"]["control_date"] = max(control_date, entry["fields"]["control_date"])
            instrument = row.get("instrument of designation", "").strip()
            if instrument:
                entry["fields"]["instrument_of_designation"] = instrument
            entry["fields"]["reference_numbers"].append(reference)
            entry["payload"]["source_rows"].append(row)

        entries = []
        for entry in grouped.values():
            if not entry["primary_name"]:
                entry["primary_name"] = next((item["value"] for item in entry["names"] if item["type"] != "alias"), "")
            if not entry["primary_name"]:
                continue
            entry["programme"] = "; ".join(dict.fromkeys(entry["fields"]["committees"]))
            entries.append(entry)
        if not entries:
            raise OfficialSanctionsSourceError("au_xlsx_no_usable_designations")
        data_as_of = max(control_dates) if control_dates else ""
        return {
            "schema_version": "au-dfat-consolidated-xlsx-v1", "source": "AU_CONSOLIDATED",
            "validation": {"valid": True, "method": "documented_column_header_validation",
                           "header_row": header_row, "data_as_of": data_as_of,
                           "schema_verified": False},
            "metadata": {"source_url": AU_XLSX_URL, "source_page": AU_SOURCE_PAGE,
                         "source_updated_at": data_as_of},
            "entry_count": len(entries), "entries": entries,
        }
    finally:
        workbook.close()


EU_XML_NAMESPACE = "http://eu.europa.ec/fpi/fsd/export"


def _eu_attr(node, *names: str) -> str:
    if node is None:
        return ""
    for name in names:
        value = node.get(name)
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


def _eu_bool(value: str) -> bool:
    return str(value or "").strip().casefold() in {"true", "1", "yes"}


def _validate_eu_financial_xsd(xml_path: str, xsd_path: str, expected_sha256: str) -> str:
    """Validate EU FSF XML against a locally pinned, self-contained official XSD."""
    schema_file = Path(xsd_path)
    if not expected_sha256 or len(expected_sha256) != 64 or any(
        char not in "0123456789abcdefABCDEF" for char in expected_sha256
    ):
        raise OfficialSanctionsSourceError("eu_xsd_sha256_pin_invalid")
    if not schema_file.is_file() or schema_file.stat().st_size <= 0 or schema_file.stat().st_size > 5 * 1024 * 1024:
        raise OfficialSanctionsSourceError("eu_xsd_file_missing_or_size_invalid")
    actual_sha256 = hashlib.sha256(schema_file.read_bytes()).hexdigest()
    if not hmac.compare_digest(actual_sha256, expected_sha256.lower()):
        raise OfficialSanctionsSourceError("eu_xsd_sha256_mismatch")

    secure_parser = etree.XMLParser(resolve_entities=False, load_dtd=False, no_network=True,
                                    huge_tree=False, remove_comments=True, recover=False)
    try:
        xsd_tree = etree.parse(str(schema_file), secure_parser)
        if xsd_tree.docinfo.doctype:
            raise OfficialSanctionsSourceError("eu_xsd_doctype_not_permitted")
        schema_root = xsd_tree.getroot()
        if _local(schema_root) != "schema" or etree.QName(schema_root).namespace != "http://www.w3.org/2001/XMLSchema":
            raise OfficialSanctionsSourceError("eu_xsd_root_invalid")
        if any(_local(node) in {"include", "import", "redefine", "override"} for node in schema_root.iter()):
            raise OfficialSanctionsSourceError("eu_xsd_external_dependencies_not_supported")
        schema = etree.XMLSchema(xsd_tree)
        xml_tree = etree.parse(xml_path, secure_parser)
        if xml_tree.docinfo.doctype:
            raise OfficialSanctionsSourceError("doctype_not_permitted")
        schema.assertValid(xml_tree)
    except OfficialSanctionsSourceError:
        raise
    except (OSError, etree.XMLSyntaxError, etree.XMLSchemaParseError, etree.DocumentInvalid) as exc:
        raise OfficialSanctionsSourceError("eu_xsd_validation_failed") from exc
    return actual_sha256


def parse_eu_financial_sanctions_xml(path: str, xsd_path: str | None = None,
                                     xsd_sha256: str | None = None) -> dict:
    """Parse Commission FSF v1.1 XML; preserve source data and legal references.

    Without a locally pinned official XSD, this performs structural validation only
    and deliberately leaves schema_verified false.
    """
    schema_digest = None
    if bool(xsd_path) != bool(xsd_sha256):
        raise OfficialSanctionsSourceError("eu_xsd_path_and_sha256_required_together")
    if xsd_path and xsd_sha256:
        schema_digest = _validate_eu_financial_xsd(path, xsd_path, xsd_sha256)
    tree = _safe_xml(path)
    root = tree.getroot()
    if _local(root).casefold() != "export" or etree.QName(root).namespace != EU_XML_NAMESPACE:
        raise OfficialSanctionsSourceError("unexpected_eu_xml_root_or_namespace")
    entities = _children(root, "sanctionEntity")
    if not entities:
        raise OfficialSanctionsSourceError("no_eu_sanction_entities")
    entries, seen_ids, programmes = [], set(), set()
    for entity in entities:
        logical_id = _eu_attr(entity, "logicalId")
        eu_reference = _eu_attr(entity, "euReferenceNumber")
        source_id = logical_id or eu_reference
        if not source_id:
            raise OfficialSanctionsSourceError("eu_record_identifier_missing")
        if source_id in seen_ids:
            raise OfficialSanctionsSourceError("duplicate_eu_record_identifier")
        seen_ids.add(source_id)
        subject = next(iter(_children(entity, "subjectType")), None)
        subject_code = _eu_attr(subject, "code").casefold()
        entity_type = {"person": "person", "enterprise": "organization", "entity": "organization",
                       "vessel": "vessel", "ship": "vessel", "aircraft": "aircraft"}.get(subject_code, "other")

        names = []
        for alias in _children(entity, "nameAlias"):
            whole = _eu_attr(alias, "wholeName") or " ".join(part for part in (
                _eu_attr(alias, "firstName"), _eu_attr(alias, "middleName"), _eu_attr(alias, "lastName")) if part)
            if not whole:
                continue
            strong_value = _eu_attr(alias, "strong")
            strong = _eu_bool(strong_value) if strong_value else True
            names.append({"value": whole, "type": "source_name", "is_low_quality": not strong,
                          "strong": strong, "first_name": _eu_attr(alias, "firstName"),
                          "middle_name": _eu_attr(alias, "middleName"), "last_name": _eu_attr(alias, "lastName"),
                          "gender": _eu_attr(alias, "gender"), "title": _eu_attr(alias, "title"),
                          "function": _eu_attr(alias, "function"), "language": _eu_attr(alias, "nameLanguage")})
        if not names:
            raise OfficialSanctionsSourceError("eu_record_name_missing")

        legal_basis, programme_values, effective_dates = [], [], []
        for regulation in _children(entity, "regulation"):
            publication_url = _text(next(iter(_children(regulation, "publicationUrl")), None))
            item = {"regulation_type": _eu_attr(regulation, "regulationType"),
                    "organisation_type": _eu_attr(regulation, "organisationType"),
                    "publication_date": _eu_attr(regulation, "publicationDate"),
                    "entry_into_force_date": _eu_attr(regulation, "entryIntoForceDate"),
                    "number_title": _eu_attr(regulation, "numberTitle"),
                    "programme": _eu_attr(regulation, "programme"), "publication_url": publication_url,
                    "logical_id": _eu_attr(regulation, "logicalId")}
            legal_basis.append(item)
            if item["programme"]:
                programme_values.append(item["programme"])
            if item["entry_into_force_date"] or item["publication_date"]:
                effective_dates.append(item["entry_into_force_date"] or item["publication_date"])
        for alias in _children(entity, "nameAlias"):
            for summary in _children(alias, "regulationSummary"):
                summary_url = _eu_attr(summary, "publicationUrl") or _text(next(iter(_children(summary, "publicationUrl")), None))
                item = {"regulation_type": _eu_attr(summary, "regulationType"),
                        "publication_date": _eu_attr(summary, "publicationDate"),
                        "number_title": _eu_attr(summary, "numberTitle"),
                        "programme": _eu_attr(summary, "programme"), "publication_url": summary_url,
                        "logical_id": _eu_attr(summary, "logicalId"), "scope": "name_alias"}
                legal_basis.append(item)
                if item["programme"]:
                    programme_values.append(item["programme"])

        identifiers = []
        for doc in _children(entity, "identification"):
            number = _eu_attr(doc, "number")
            if number:
                identifiers.append({"type": _eu_attr(doc, "identificationTypeDescription", "identificationTypeCode") or "unknown",
                    "value": number, "issuing_country": _eu_attr(doc, "countryIso2Code"),
                    "issued_by": _eu_attr(doc, "issuedBy"), "known_expired": _eu_bool(_eu_attr(doc, "knownExpired")),
                    "known_false": _eu_bool(_eu_attr(doc, "knownFalse")), "reported_lost": _eu_bool(_eu_attr(doc, "reportedLost")),
                    "revoked_by_issuer": _eu_bool(_eu_attr(doc, "revokedByIssuer")),
                    "diplomatic": _eu_bool(_eu_attr(doc, "diplomatic"))})
        addresses = []
        for node in _children(entity, "address"):
            item = {key: _eu_attr(node, key) for key in ("street", "city", "zipCode", "region", "place", "poBox",
                    "countryIso2Code", "countryDescription", "asAtListingTime")}
            if any(item.values()):
                addresses.append(item)
        births = []
        for node in _children(entity, "birthdate"):
            item = {key: _eu_attr(node, key) for key in ("birthdate", "year", "monthOfYear", "dayOfMonth",
                    "circa", "calendarType", "city", "zipCode", "countryIso2Code")}
            if any(item.values()):
                births.append(item)
        citizenships = []
        for node in _children(entity, "citizenship"):
            item = {"country_iso2": _eu_attr(node, "countryIso2Code"),
                    "country": _eu_attr(node, "countryDescription")}
            if any(item.values()):
                citizenships.append(item)
        contacts = [{"key": _eu_attr(node, "key"), "value": _eu_attr(node, "value")}
                    for node in _children(entity, "contactInfo")
                    if _eu_attr(node, "key") or _eu_attr(node, "value")]
        programmes.update(programme_values)
        remark = _text(next(iter(_children(entity, "remark")), None))
        entries.append({
            "source_id": source_id, "eu_reference_number": eu_reference,
            "united_nation_id": _eu_attr(entity, "unitedNationId"), "entity_type": entity_type,
            "primary_name": names[0]["value"], "names": names, "identifiers": identifiers,
            "jurisdiction": "EU", "list_id": "EU_FINANCIAL_SANCTIONS",
            "programme": "; ".join(dict.fromkeys(programme_values)), "measures": ["asset_freeze"],
            "legal_basis": legal_basis,
            "effective_from": _eu_attr(entity, "designationDate") or (min(effective_dates) if effective_dates else None),
            "fields": {"addresses": addresses, "birth_dates": births, "citizenships": citizenships,
                       "contact_info": contacts, "remarks": [remark] if remark else [],
                       "designation_details": _eu_attr(entity, "designationDetails")},
            "payload": _xml_value(entity),
        })
    generated, file_id = root.get("generationDate") or "", root.get("globalFileId") or ""
    return {"schema_version": "eu-fsf-xml-v1.1", "source": "EU_FINANCIAL",
            "validation": {"valid": True, "method": "secure_xml_structural_validation",
                "root_element": _local(root), "namespace": EU_XML_NAMESPACE,
                "data_as_of": generated, "global_file_id": file_id, "schema_verified": bool(schema_digest),
                "schema_validation_method": "pinned_local_xsd" if schema_digest else "secure_xml_structural_validation",
                "xsd_sha256": schema_digest},
            "metadata": {"source_url": EU_FINANCIAL_XML_URL, "source_updated_at": generated,
                "global_file_id": file_id, "programmes": sorted(programmes)},
            "entry_count": len(entries), "entries": entries}



def fetch_official_snapshot(source_id: str, output_path: str, eu_xsd_path: str | None = None,
                            eu_xsd_sha256: str | None = None) -> dict:
    sources = {
        "UN_SC_CONSOLIDATED": (UN_XML_URL, parse_un_consolidated_xml, "xml"),
        "UK_SANCTIONS": (UK_CSV_URL, parse_uk_sanctions_csv, "csv"),
        "OFAC_SDN": (OFAC_SDN_XML_URL, parse_ofac_sdn_xml, "xml"),
        "CA_AUTONOMOUS": (CA_SANCTIONS_XML_URL, parse_canada_sanctions_xml, "xml"),
        "AU_CONSOLIDATED": (AU_XLSX_URL, parse_australia_sanctions_xlsx, "xlsx"),
        "EU_FINANCIAL": (EU_FINANCIAL_XML_URL, parse_eu_financial_sanctions_xml, "xml"),
    }
    if source_id not in sources:
        raise OfficialSanctionsSourceError("source_adapter_not_implemented")
    url, parser, extension = sources[source_id]
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = output.with_suffix(output.suffix + ".download")
    snapshot_temp = output.with_suffix(output.suffix + ".snapshot.tmp")
    digest = hashlib.sha256()
    total = 0
    response_provenance = {}
    try:
        with httpx.stream("GET", url, timeout=TIMEOUT, follow_redirects=True,
                          headers={"User-Agent": "SovereignAI-SanctionsImporter/1.0"}) as response:
            response.raise_for_status()
            if response.url.host not in ALLOWED_HOSTS:
                raise OfficialSanctionsSourceError("publisher_redirect_host_not_allowed")
            if "text/html" in response.headers.get("content-type", "").lower():
                raise OfficialSanctionsSourceError("publisher_returned_html")
            response_provenance = {
                "requested_url": url,
                "final_url": str(response.url),
                "content_type": response.headers.get("content-type", ""),
                "content_length_header": response.headers.get("content-length", ""),
                "etag": response.headers.get("etag", ""),
                "last_modified": response.headers.get("last-modified", ""),
            }
            with temp.open("wb") as stream:
                for chunk in response.iter_bytes(64 * 1024):
                    total += len(chunk)
                    if total > MAX_SOURCE_BYTES:
                        raise OfficialSanctionsSourceError("publisher_file_exceeds_size_limit")
                    digest.update(chunk)
                    stream.write(chunk)
        if total == 0:
            raise OfficialSanctionsSourceError("publisher_file_empty")
        snapshot = (parser(str(temp), xsd_path=eu_xsd_path, xsd_sha256=eu_xsd_sha256)
                    if source_id == "EU_FINANCIAL" else parser(str(temp)))
        snapshot["metadata"]["payload_sha256"] = digest.hexdigest()
        snapshot["metadata"]["retrieval"] = {
            **response_provenance,
            "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "payload_size_bytes": total,
        }
        snapshot_temp.write_text(json.dumps(snapshot, ensure_ascii=False, sort_keys=True), encoding="utf-8")
        snapshot_temp.replace(output)
        temp.unlink(missing_ok=True)
    except Exception:
        temp.unlink(missing_ok=True)
        snapshot_temp.unlink(missing_ok=True)
        raise
    return {"source_id": source_id, "entry_count": snapshot["entry_count"],
            "payload_sha256": digest.hexdigest(), "output": str(output),
            "validation": snapshot["validation"]}
