"""Conservative, explainable candidate matching for global sanctions records."""
from difflib import SequenceMatcher
import re
import unicodedata


def normalize_name(value: str) -> str:
    value = unicodedata.normalize("NFKC", value or "").casefold()
    return " ".join(re.findall(r"[\w]+", value, flags=re.UNICODE))


def name_similarity(query: str, candidate: str) -> float:
    left, right = normalize_name(query), normalize_name(candidate)
    if not left or not right:
        return 0.0
    if left == right:
        return 1.0
    sequence = SequenceMatcher(None, left, right).ratio()
    left_tokens, right_tokens = set(left.split()), set(right.split())
    overlap = len(left_tokens & right_tokens) / max(1, len(left_tokens | right_tokens))
    return max(sequence, overlap)


def normalize_import_entry(source_id: str, entry: dict, source_url: str = "") -> dict:
    if not isinstance(entry, dict):
        raise ValueError("entry_must_be_object")
    source_record_id = str(entry.get("source_record_id") or entry.get("source_id") or entry.get("id") or "").strip()
    if not source_record_id:
        raise ValueError("source_record_id_required")
    raw_names = entry.get("names") or entry.get("aliases") or []
    names = []
    if isinstance(raw_names, str):
        raw_names = [{"value": raw_names, "type": "primary"}]
    for item in raw_names:
        if isinstance(item, str):
            value, item_type, low_quality = item.strip(), "alias", False
        elif isinstance(item, dict):
            value = str(item.get("value") or item.get("name") or "").strip()
            item_type = str(item.get("type") or item.get("element") or "alias")[:80]
            low_quality = bool(item.get("is_low_quality", False))
        else:
            continue
        if value and not any(n["value"] == value and n["type"] == item_type for n in names):
            names.append({"value": value, "type": item_type, "is_low_quality": low_quality})
    primary = str(entry.get("primary_name") or next((n["value"] for n in names if n["type"].lower() in {"primary", "name"}), "") or (names[0]["value"] if names else "")).strip()
    if not primary:
        raise ValueError("primary_name_required")
    if not any(n["value"] == primary for n in names):
        names.insert(0, {"value": primary, "type": "primary", "is_low_quality": False})
    identifiers = entry.get("identifiers")
    if identifiers is None:
        identifiers = []
        # OFAC Enhanced XML parser exposes typed features as parallel path arrays.
        fields = entry.get("fields") if isinstance(entry.get("fields"), dict) else {}
        feature_types = fields.get("feature.@featureTypeId", [])
        feature_values = fields.get("feature.value", [])
        if isinstance(feature_types, list) and isinstance(feature_values, list):
            identifiers = [
                {"type": feature_type, "value": feature_value}
                for feature_type, feature_value in zip(feature_types, feature_values)
                if feature_type and feature_value
            ]
    if not isinstance(identifiers, list):
        raise ValueError("identifiers_must_be_list")
    clean_identifiers = []
    for identifier in identifiers:
        if isinstance(identifier, dict) and str(identifier.get("value", "")).strip():
            clean_identifiers.append({
                "type": str(identifier.get("type") or "unknown")[:80],
                "value": str(identifier["value"]).strip()[:300],
                "issuing_country": str(identifier.get("issuing_country") or "")[:8],
            })
    payload = entry
    raw_entity_type = str(entry.get("entity_type") or "unknown").strip().casefold()
    entity_type = {
        "individual": "person", "person": "person",
        "entity": "organization", "organization": "organization", "company": "organization",
        "ship": "vessel", "vessel": "vessel", "aircraft": "aircraft",
    }.get(raw_entity_type, "unknown")
    return {
        "source_id": source_id,
        "source_record_id": source_record_id[:200],
        "primary_name": primary[:1000],
        "names": names,
        "identifiers": clean_identifiers,
        "entity_type": entity_type,
        "jurisdiction": str(entry.get("jurisdiction") or "")[:16],
        "list_id": str(entry.get("list_id") or entry.get("sanctions_list")
                       or "; ".join(str(value) for value in entry.get("sanctions_lists", []) if value))[:160],
        "programme": str(entry.get("programme") or entry.get("program") or entry.get("sanctions_type")
                         or "; ".join(str(value) for value in entry.get("sanctions_types", []) if value))[:2000],
        "measures": entry.get("measures") if isinstance(entry.get("measures"), list) else [],
        "legal_basis": entry.get("legal_basis") if isinstance(entry.get("legal_basis"), list) else [],
        "effective_from": entry.get("effective_from"),
        "effective_to": entry.get("effective_to"),
        "source_url": source_url[:2000],
        "payload": payload,
    }



def entity_type_matches(subject_type: str, record_type: str) -> bool:
    """Only compare like-for-like subjects; unknown records need explicit review."""
    allowed = {
        "person": {"person"},
        "organization": {"organization"},
        "vessel": {"vessel"},
        "aircraft": {"aircraft"},
        "other": {"other", "unknown"},
    }
    return record_type in allowed.get(subject_type, set())
