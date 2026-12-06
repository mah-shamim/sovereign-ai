"""Tenant-authenticated global sanctions source status and advisory screening."""
import hashlib
import json
import re
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import text

from app.core.audit import audit_event
from app.core.db import db_session
from app.core.security import require_permissions
from app.services.global_sanctions_registry import list_sources
from app.services.sanctions_freshness import evaluate_snapshot_freshness
from app.services.sanctions_screening import entity_type_matches, name_similarity, normalize_name

router = APIRouter(prefix="/api/v1/sanctions", tags=["Global Sanctions"])


class IdentifierInput(BaseModel):
    type: str = Field(default="unknown", min_length=1, max_length=80)
    value: str = Field(min_length=1, max_length=300)


class ScreeningRequest(BaseModel):
    subject_type: str = Field(default="person", pattern="^(person|organization|vessel|aircraft|other)$")
    subject_name: str = Field(default="", max_length=500)
    identifiers: list[IdentifierInput] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def require_search_key(self):
        if not self.subject_name.strip() and not self.identifiers:
            raise ValueError("Provide a subject name or at least one identifier")
        return self


@router.get("/sources")
def sources(user=Depends(require_permissions("sanctions.sources.read"))):
    with db_session(user["tenant"]) as db:
        rows = db.execute(text("""
          SELECT DISTINCT ON (source_id) source_id,status,source_updated_at,fetched_at,
                 payload_sha256,record_count,parser_version,metadata
          FROM sanctions_source_snapshots
          ORDER BY source_id,fetched_at DESC
        """)).mappings().all()
    snapshots = {row["source_id"]: dict(row) for row in rows}
    result = []
    for source in list_sources():
        row = dict(source)
        latest = snapshots.get(source["source_id"])
        row["latest_snapshot"] = latest
        row["freshness"] = evaluate_snapshot_freshness(source["source_id"], latest)
        result.append(row)
    return {"items": result, "notice": "Catalog presence does not mean the source has been imported."}


@router.post("/screen", status_code=200)
def screen(data: ScreeningRequest, user=Depends(require_permissions("sanctions.screen"))):
    query_name = data.subject_name.strip()
    identifiers = [{"type": item.type, "value": item.value.strip()} for item in data.identifiers]
    if len(query_name) < 2 and not identifiers:
        raise HTTPException(422, "Name must contain at least two characters or an identifier is required")

    clauses, params = [], {}
    if query_name:
        tokens = [token for token in re.findall(r"[\w]+", normalize_name(query_name)) if len(token) >= 3][:5]
        params["exact_name"] = query_name
        clauses.append("lower(primary_name)=lower(:exact_name)")
        safe_name_pattern = query_name.replace("%", "").replace("_", "")
        params["name_pattern"] = "%" + safe_name_pattern + "%"
        clauses.append("(primary_name ILIKE :name_pattern OR names::text ILIKE :name_pattern)")
        for index, token in enumerate(tokens):
            key = f"name_token_{index}"
            params[key] = f"%{token}%"
            clauses.append(f"(primary_name ILIKE :{key} OR names::text ILIKE :{key})")
    for index, identifier in enumerate(identifiers):
        key = f"identifier_{index}"
        type_key = f"identifier_type_{index}"
        params[key] = identifier["value"]
        params[type_key] = identifier["type"]
        clauses.append(f"""EXISTS (
          SELECT 1 FROM jsonb_array_elements(identifiers) ident
          WHERE upper(ident->>'value')=upper(:{key})
            AND (:{type_key}='unknown' OR upper(ident->>'type')=upper(:{type_key}))
        )""")
    params["subject_type"] = data.subject_type
    params["limit"] = 300
    with db_session(user["tenant"]) as db:
        active_sources = db.execute(text("""
          SELECT DISTINCT s.source_id FROM sanctions_source_snapshots s
          JOIN sanctions_records r ON r.snapshot_id=s.id AND r.active=true
          WHERE s.status='active' AND s.record_count>0 ORDER BY s.source_id
        """)).scalars().all()
        freshness_rows = db.execute(text("""
          SELECT DISTINCT ON (source_id) source_id,fetched_at,metadata
          FROM sanctions_source_snapshots WHERE status='active'
          ORDER BY source_id,fetched_at DESC
        """)).mappings().all()
        freshness_by_source = {
            row["source_id"]: evaluate_snapshot_freshness(
                row["source_id"], {"fetched_at": row["fetched_at"], "metadata": row["metadata"]}
            ) for row in freshness_rows
        }
        rows = db.execute(text("""
          SELECT id,source_id,source_record_id,entity_type,primary_name,names,identifiers,
                 jurisdiction,list_id,programme,measures,legal_basis,effective_from,effective_to,
                 source_url,source_updated_at,snapshot_id
          FROM sanctions_records
          WHERE active=true AND (entity_type=:subject_type OR (:subject_type='other' AND entity_type='unknown')) AND (""" + " OR ".join(clauses) + """)
          ORDER BY source_id,primary_name LIMIT :limit
        """), params).mappings().all()

        candidates = []
        requested_identifiers = {(item["type"].casefold(), item["value"].casefold()) for item in identifiers}
        for row in rows:
            if not entity_type_matches(data.subject_type, row["entity_type"]):
                continue
            name_values = [(row["primary_name"], False)]
            name_values.extend(
                (item.get("value", ""), bool(item.get("is_low_quality", False)))
                for item in (row["names"] or []) if isinstance(item, dict)
            )
            exact_identifier = any(
                str(item.get("value", "")).casefold() == requested_value
                and (requested_type == "unknown" or str(item.get("type", "unknown")).casefold() == requested_type)
                for item in (row["identifiers"] or []) if isinstance(item, dict)
                for requested_type, requested_value in requested_identifiers
            )
            scored_names = [
                (name_similarity(query_name, candidate) * (0.70 if low_quality else 1.0), candidate, low_quality)
                for candidate, low_quality in name_values if query_name and candidate
            ]
            best_name_score, matched_name, matched_low_quality = max(scored_names, default=(0.0, "", False))
            exact_name = query_name and any(
                not low_quality and normalize_name(query_name) == normalize_name(candidate)
                for candidate, low_quality in name_values
            )
            if not exact_identifier and not exact_name and best_name_score < 0.55:
                continue
            match_type = ("exact_identifier" if exact_identifier else "exact_name" if exact_name
                          else "low_quality_alias_candidate" if matched_low_quality else "possible_name")
            candidates.append({
                "source_id": row["source_id"], "source_record_id": row["source_record_id"],
                "entity_type": row["entity_type"], "primary_name": row["primary_name"],
                "names": row["names"], "identifiers": row["identifiers"],
                "jurisdiction": row["jurisdiction"], "list_id": row["list_id"],
                "programme": row["programme"], "measures": row["measures"],
                "legal_basis": row["legal_basis"], "effective_from": row["effective_from"],
                "effective_to": row["effective_to"], "source_url": row["source_url"],
                "source_updated_at": row["source_updated_at"],
                "match_type": match_type, "matched_name": matched_name,
                "matched_name_quality": "low" if matched_low_quality else "normal",
                "name_similarity": round(best_name_score, 4),
            })
        candidates.sort(key=lambda item: (item["match_type"] != "exact_identifier",
                                          item["match_type"] != "exact_name",
                                          -item["name_similarity"]))
        screening_id = str(uuid4())
        outcome = ("possible_match" if candidates else
                   "no_match_in_available_sources" if active_sources else "insufficient_data")
        digest = hashlib.sha256(json.dumps({
            "name": normalize_name(query_name),
            "identifiers": sorted([list(item) for item in requested_identifiers]),
        }, sort_keys=True).encode()).hexdigest()
        db.execute(text("""
          INSERT INTO sanctions_screening_queries
          (id,tenant_id,actor_id,subject_type,subject_name,identifiers,outcome,candidate_count)
          VALUES (:id,:tenant,:actor,:type,:name,CAST(:identifiers AS jsonb),:outcome,:count)
        """), {"id": screening_id, "tenant": user["tenant"], "actor": user["sub"],
               "type": data.subject_type, "name": query_name,
               "identifiers": json.dumps(identifiers), "outcome": outcome, "count": len(candidates)})
        audit_event("sanctions.screening.performed", user["sub"], user["tenant"], {
            "screening_id": screening_id, "query_sha256": digest,
            "candidate_count": len(candidates), "outcome": outcome,
        }, db=db)
    return {
        "screening_id": screening_id, "outcome": outcome, "candidate_count": len(candidates),
        "sources_scanned": active_sources,
        "source_freshness": {source_id: freshness_by_source[source_id]
                             for source_id in active_sources if source_id in freshness_by_source},
        "stale_sources": [source_id for source_id in active_sources
                          if freshness_by_source.get(source_id, {}).get("stale", True)],
        "candidates": candidates[:100],
        "decision": "human_review_required",
        "notice": ("A candidate match is not a legal determination. Verify the current official source, identifiers, applicable jurisdiction, measures and legal instruments. No account or transaction action was taken."
                   if candidates else "No match was found only within the sources currently imported. This is not a global no-match result. Verify the applicable official lists; no account or transaction action was taken."),
    }
