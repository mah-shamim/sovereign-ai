"""Atomically activate a validated normalized sanctions snapshot.

Use a dedicated SANCTIONS_IMPORT_DATABASE_URL with narrowly scoped INSERT/UPDATE
privileges on sanctions_source_snapshots and sanctions_records. Never use the
application runtime credentials or a superuser in production.
"""
import argparse
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from sqlalchemy import create_engine, text

from app.services.global_sanctions_registry import get_source
from app.services.sanctions_screening import normalize_import_entry

PARSER_VERSION = "global-normalized-json-v1"
SOURCE_ALIASES = {"OFAC_NON_SDN_ENHANCED": {"OFAC_CONSOLIDATED_NON_SDN_ENHANCED"}}


def import_snapshot(path: str, source_id: str, database_url: str) -> dict:
    source = get_source(source_id)
    raw = Path(path).read_bytes()
    if len(raw) > 150 * 1024 * 1024:
        raise ValueError("snapshot_exceeds_150_mib")
    digest = hashlib.sha256(raw).hexdigest()
    snapshot = json.loads(raw)
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("entries"), list):
        raise ValueError("invalid_snapshot_shape")
    supplied_source = snapshot.get("source")
    if supplied_source not in ({source_id} | SOURCE_ALIASES.get(source_id, set())):
        raise ValueError("snapshot_source_id_mismatch")
    schema_version = snapshot.get("schema_version")
    if not isinstance(schema_version, str) or not schema_version.strip() or len(schema_version) > 80:
        raise ValueError("snapshot_schema_version_required")
    validation = snapshot.get("validation")
    if not isinstance(validation, dict) or validation.get("valid") is not True:
        raise ValueError("snapshot_must_be_validated")
    if source_id in {"CA_AUTONOMOUS", "AU_CONSOLIDATED", "EU_FINANCIAL"} and validation.get("schema_verified") is not True:
        raise ValueError("source_schema_not_verified")
    metadata = snapshot.get("metadata") or {}
    if not isinstance(metadata, dict):
        raise ValueError("snapshot_metadata_must_be_object")
    publisher_digest = metadata.get("payload_sha256") or metadata.get("xml_sha256") or digest
    if not isinstance(publisher_digest, str) or len(publisher_digest) != 64 or any(ch not in "0123456789abcdefABCDEF" for ch in publisher_digest):
        raise ValueError("publisher_payload_sha256_invalid")
    entries = snapshot["entries"]
    if not entries or len(entries) != int(snapshot.get("entry_count", -1)):
        raise ValueError("snapshot_entry_count_mismatch")
    source_url = metadata.get("source_url") or source.data_url or source.source_page
    if not isinstance(source_url, str) or not source_url.startswith("https://"):
        raise ValueError("snapshot_source_url_invalid")
    normalized = [normalize_import_entry(source_id, item, source_url) for item in entries]
    ids = [item["source_record_id"] for item in normalized]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate_source_record_id")
    metadata["importer_version"] = PARSER_VERSION
    snapshot_id = str(uuid4())
    source_updated = metadata.get("source_updated_at") or validation.get("data_as_of")
    if source_updated:
        try:
            source_updated = datetime.fromisoformat(str(source_updated).replace("Z", "+00:00"))
        except ValueError:
            source_updated = None
    engine = create_engine(database_url, pool_pre_ping=True)
    try:
        with engine.begin() as db:
            db.execute(text("""
              INSERT INTO sanctions_source_snapshots
              (id,source_id,status,source_updated_at,payload_sha256,record_count,parser_version,metadata)
              VALUES (:id,:source,'loading',:updated,:sha,:count,:parser,CAST(:metadata AS jsonb))
            """), {"id": snapshot_id, "source": source_id, "updated": source_updated,
                   "sha": publisher_digest.lower(), "count": len(normalized), "parser": schema_version,
                   "metadata": json.dumps(metadata)})
            for item in normalized:
                payload = item["payload"]
                record_hash = hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
                db.execute(text("""
                  INSERT INTO sanctions_records
                  (id,source_id,source_record_id,snapshot_id,active,entity_type,primary_name,names,
                   identifiers,jurisdiction,list_id,programme,measures,legal_basis,effective_from,
                   effective_to,source_url,source_updated_at,payload_sha256,payload)
                  VALUES (:id,:source,:record,:snapshot,true,:type,:name,CAST(:names AS jsonb),
                   CAST(:identifiers AS jsonb),:jurisdiction,:list_id,:programme,
                   CAST(:measures AS jsonb),CAST(:legal_basis AS jsonb),:from_date,:to_date,
                   :url,:updated,:hash,CAST(:payload AS jsonb))
                """), {"id": str(uuid4()), "source": source_id, "record": item["source_record_id"],
                       "snapshot": snapshot_id, "type": item["entity_type"], "name": item["primary_name"],
                       "names": json.dumps(item["names"], ensure_ascii=False),
                       "identifiers": json.dumps(item["identifiers"], ensure_ascii=False),
                       "jurisdiction": item["jurisdiction"] or source.jurisdiction,
                       "list_id": item["list_id"] or source.list_name, "programme": item["programme"],
                       "measures": json.dumps(item["measures"], ensure_ascii=False),
                       "legal_basis": json.dumps(item["legal_basis"], ensure_ascii=False),
                       "from_date": item["effective_from"], "to_date": item["effective_to"],
                       "url": item["source_url"], "updated": source_updated, "hash": record_hash,
                       "payload": json.dumps(payload, ensure_ascii=False, sort_keys=True)})
            db.execute(text("UPDATE sanctions_records SET active=false WHERE source_id=:source AND active=true"),
                       {"source": source_id})
            db.execute(text("UPDATE sanctions_records SET active=true WHERE snapshot_id=:snapshot"),
                       {"snapshot": snapshot_id})
            db.execute(text("UPDATE sanctions_source_snapshots SET status='superseded' WHERE source_id=:source AND status='active'"),
                       {"source": source_id})
            db.execute(text("UPDATE sanctions_source_snapshots SET status='active' WHERE id=:id"),
                       {"id": snapshot_id})
    finally:
        engine.dispose()
    return {"source_id": source_id, "snapshot_id": snapshot_id,
            "record_count": len(normalized), "payload_sha256": publisher_digest.lower(),
            "activated_at": datetime.now(timezone.utc).isoformat()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True)
    parser.add_argument("--snapshot", required=True)
    args = parser.parse_args()
    database_url = os.environ.get("SANCTIONS_IMPORT_DATABASE_URL")
    if not database_url:
        raise SystemExit("SANCTIONS_IMPORT_DATABASE_URL is required")
    print(json.dumps(import_snapshot(args.snapshot, args.source, database_url), indent=2))


if __name__ == "__main__":
    main()
