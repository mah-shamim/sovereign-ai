"""Secure parser for OFAC's non-SDN Consolidated List Enhanced XML.

The importer preserves enhanced-standard fields rather than flattening the source
into the legacy CSV model. It is a data-ingestion component, not a legal decision.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Iterator

import httpx
from lxml import etree

SOURCE_XML_URL = "https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/CONS_ENHANCED.XML"
SOURCE_XSD_URL = "https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/ENHANCED_XML.xsd"
SOURCE_NAME = "OFAC_CONSOLIDATED_NON_SDN_ENHANCED"
MAX_XML_BYTES = 120 * 1024 * 1024
MAX_XSD_BYTES = 5 * 1024 * 1024
HTTP_TIMEOUT = httpx.Timeout(30.0, connect=10.0)


class SanctionsImportError(ValueError):
    """Invalid or unsafe sanctions source input."""


def _safe_parser() -> etree.XMLParser:
    return etree.XMLParser(
        resolve_entities=False, load_dtd=False, no_network=True,
        huge_tree=False, remove_comments=True, recover=False,
    )


def _download(url: str, destination: Path, max_bytes: int) -> str:
    digest = hashlib.sha256()
    total = 0
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        with httpx.stream("GET", url, timeout=HTTP_TIMEOUT, follow_redirects=True,
                          headers={"User-Agent": "SovereignAI-SanctionsImporter/1.0"}) as response:
            response.raise_for_status()
            content_type = response.headers.get("content-type", "").lower()
            if "text/html" in content_type:
                raise SanctionsImportError("publisher_returned_html_not_data")
            with destination.open("wb") as output:
                for chunk in response.iter_bytes(64 * 1024):
                    total += len(chunk)
                    if total > max_bytes:
                        raise SanctionsImportError("source_file_exceeds_size_limit")
                    digest.update(chunk)
                    output.write(chunk)
    except (httpx.HTTPError, OSError) as exc:
        destination.unlink(missing_ok=True)
        raise SanctionsImportError("source_download_failed") from exc
    if total == 0:
        destination.unlink(missing_ok=True)
        raise SanctionsImportError("empty_source_file")
    return digest.hexdigest()


def download_official_files(directory: str) -> tuple[Path, Path, dict]:
    target = Path(directory).resolve()
    xml_path, xsd_path = target / "CONS_ENHANCED.XML", target / "ENHANCED_XML.xsd"
    xml_sha = _download(SOURCE_XML_URL, xml_path, MAX_XML_BYTES)
    xsd_sha = _download(SOURCE_XSD_URL, xsd_path, MAX_XSD_BYTES)
    return xml_path, xsd_path, {
        "source": SOURCE_NAME, "source_url": SOURCE_XML_URL,
        "schema_url": SOURCE_XSD_URL, "xml_sha256": xml_sha, "xsd_sha256": xsd_sha,
    }


def validate_xml(xml_path: str, xsd_path: str) -> dict:
    """Validate against the separately downloaded official XSD; no remote schema fetch."""
    try:
        schema_doc = etree.parse(str(xsd_path), _safe_parser())
        schema = etree.XMLSchema(schema_doc)
        document = etree.parse(str(xml_path), _safe_parser())
        if document.docinfo.doctype:
            raise SanctionsImportError("doctype_not_permitted")
        schema.assertValid(document)
        root = document.getroot()
    except SanctionsImportError:
        raise
    except (OSError, etree.XMLSyntaxError, etree.XMLSchemaParseError,
            etree.DocumentInvalid) as exc:
        raise SanctionsImportError("xml_schema_validation_failed") from exc
    return {
        "root_element": _local(root),
        "namespace": etree.QName(root).namespace or "",
        "valid": True,
        "data_as_of": root.get("datePublished") or root.get("dataAsOf") or root.get("DatePublished"),
    }


def _local(element) -> str:
    return etree.QName(element).localname


def _text(element) -> str:
    return " ".join(" ".join(element.itertext()).split())


def _flatten(element, prefix: str = "") -> dict[str, list[str]]:
    """Flatten leaf values with their complete parent path and preserve attributes."""
    fields: dict[str, list[str]] = {}

    def visit(node, parent_path: str = "") -> None:
        path = f"{parent_path}.{_local(node)}" if parent_path else _local(node)
        children = [child for child in node if isinstance(child.tag, str)]
        if children:
            for child in children:
                visit(child, path)
        else:
            value = _text(node)
            if value:
                fields.setdefault(path, []).append(value)
        for attr, attr_value in node.attrib.items():
            fields.setdefault(f"{path}.@{_local_attr(attr)}", []).append(attr_value)

    for child in element:
        if isinstance(child.tag, str):
            visit(child, prefix)
    return fields


def _local_attr(name: str) -> str:
    return name.rsplit("}", 1)[-1]


def _entry_name_candidates(element) -> list[dict]:
    names = []
    accepted = {"name", "primaryname", "alias", "namepart", "translation"}
    for node in element.iter():
        tag = _local(node).lower()
        if tag not in accepted:
            continue
        value = _text(node)
        if not value:
            continue
        attrs = {_local_attr(k): v for k, v in node.attrib.items()}
        # Enhanced XML may put isLowQuality on a containing <name>/<alias>
        # element while the actual text is nested in <namePart>.
        if tag == "namepart" and "isLowQuality" not in attrs:
            for ancestor in node.iterancestors():
                if _local(ancestor).lower() in {"name", "alias"}:
                    ancestor_attrs = {_local_attr(k): v for k, v in ancestor.attrib.items()}
                    if "isLowQuality" in ancestor_attrs:
                        attrs["isLowQuality"] = ancestor_attrs["isLowQuality"]
                    break
        names.append({
            "value": value,
            "element": _local(node),
            "attributes": attrs,
            "is_low_quality": str(attrs.get("isLowQuality", "")).lower() in {"true", "1", "yes"},
        })
    # Keep source order but remove exact duplicate values + element metadata.
    seen, result = set(), []
    for item in names:
        marker = (item["value"], item["element"], json.dumps(item["attributes"], sort_keys=True))
        if marker not in seen:
            seen.add(marker)
            result.append(item)
    return result


def iter_entries(xml_path: str) -> Iterator[dict]:
    """Yield top-level designation records; retain all nested enhanced fields."""
    try:
        tree = etree.parse(str(xml_path), _safe_parser())
    except (OSError, etree.XMLSyntaxError) as exc:
        raise SanctionsImportError("invalid_or_unsafe_xml") from exc
    root = tree.getroot()
    if tree.docinfo.doctype:
        raise SanctionsImportError("doctype_not_permitted")
    if not list(root):
        raise SanctionsImportError("sanctions_document_has_no_entries")
    count = 0
    for node in root:
        names = _entry_name_candidates(node)
        if not names:
            continue
        attrs = {_local_attr(k): v for k, v in node.attrib.items()}
        source_id = next((attrs[k] for k in ("id", "uid", "entityId", "ent_num") if attrs.get(k)), None)
        canonical = etree.tostring(node, method="c14n", exclusive=True)
        source_id = source_id or hashlib.sha256(canonical).hexdigest()
        yield {
            "source_id": str(source_id),
            "entity_type": next((v for k, values in _flatten(node).items()
                                 if k.lower().endswith(("entitytype", "grouptype", "type"))
                                 for v in values[:1]), None),
            "names": names,
            "sanctions_types": _flatten(node).get("sanctionsType", []),
            "sanctions_lists": _flatten(node).get("sanctionsList", []),
            "fields": _flatten(node),
            "source_attributes": attrs,
        }
        count += 1
    if count == 0:
        raise SanctionsImportError("no_designation_records_recognized")


def build_snapshot(xml_path: str, xsd_path: str, metadata: dict | None = None) -> dict:
    validation = validate_xml(xml_path, xsd_path)
    entries = list(iter_entries(xml_path))
    return {
        "schema_version": "ofac-enhanced-import-v1",
        "source": SOURCE_NAME,
        "validation": validation,
        "metadata": metadata or {},
        "entry_count": len(entries),
        "entries": entries,
    }


def write_snapshot(xml_path: str, xsd_path: str, output_path: str,
                   metadata: dict | None = None) -> dict:
    snapshot = build_snapshot(xml_path, xsd_path, metadata)
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(target.suffix + ".tmp")
    temp.write_text(json.dumps(snapshot, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    temp.replace(target)
    return {k: snapshot[k] for k in ("source", "entry_count", "validation", "metadata")}
