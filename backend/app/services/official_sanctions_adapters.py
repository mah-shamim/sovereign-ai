"""Fixed-endpoint official sanctions adapters for UN XML and UK Sanctions List CSV.

These parsers preserve raw publisher records and do not infer legal consequences.
"""
from __future__ import annotations

import csv
import hashlib
import json
from collections import OrderedDict
from datetime import datetime
from pathlib import Path
from typing import Iterable

import httpx
from lxml import etree

UN_XML_URL = "https://scsanctions.un.org/resources/xml/en/consolidated.xml"
OFAC_SDN_XML_URL = "https://www.treasury.gov/ofac/downloads/sdn.xml"
CA_SANCTIONS_XML_URL = "https://international.gc.ca/world-monde/assets/office_docs/international_relations-relations_internationales/sanctions/sema-lmes.xml"
UK_CSV_URL = "https://sanctionslist.fcdo.gov.uk/docs/UK-Sanctions-List.csv"
MAX_SOURCE_BYTES = 40 * 1024 * 1024
TIMEOUT = httpx.Timeout(45.0, connect=10.0)
ALLOWED_HOSTS = {"scsanctions.un.org", "sanctionslist.fcdo.gov.uk", "www.treasury.gov", "treasury.gov", "international.gc.ca"}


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


def fetch_official_snapshot(source_id: str, output_path: str) -> dict:
    sources = {
        "UN_SC_CONSOLIDATED": (UN_XML_URL, parse_un_consolidated_xml, "xml"),
        "UK_SANCTIONS": (UK_CSV_URL, parse_uk_sanctions_csv, "csv"),
        "OFAC_SDN": (OFAC_SDN_XML_URL, parse_ofac_sdn_xml, "xml"),
        "CA_AUTONOMOUS": (CA_SANCTIONS_XML_URL, parse_canada_sanctions_xml, "xml"),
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
    try:
        with httpx.stream("GET", url, timeout=TIMEOUT, follow_redirects=True,
                          headers={"User-Agent": "SovereignAI-SanctionsImporter/1.0"}) as response:
            response.raise_for_status()
            if response.url.host not in ALLOWED_HOSTS:
                raise OfficialSanctionsSourceError("publisher_redirect_host_not_allowed")
            if "text/html" in response.headers.get("content-type", "").lower():
                raise OfficialSanctionsSourceError("publisher_returned_html")
            with temp.open("wb") as stream:
                for chunk in response.iter_bytes(64 * 1024):
                    total += len(chunk)
                    if total > MAX_SOURCE_BYTES:
                        raise OfficialSanctionsSourceError("publisher_file_exceeds_size_limit")
                    digest.update(chunk)
                    stream.write(chunk)
        if total == 0:
            raise OfficialSanctionsSourceError("publisher_file_empty")
        snapshot = parser(str(temp))
        snapshot["metadata"]["payload_sha256"] = digest.hexdigest()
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
