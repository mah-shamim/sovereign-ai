"""Tenant-scoped manual data intake and bounded CSV/XLSX imports."""
import csv
import io
import itertools
import json
import re
import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from openpyxl import load_workbook
from sqlalchemy import text

from app.core.audit import audit_event
from app.core.db import db_session
from app.core.security import require_permissions

router = APIRouter(prefix="/api/v1/data-collection", tags=["Data Collection"])
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_ROWS = 5000


def _read_rows(raw: bytes, filename: str):
    suffix = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if suffix == "csv":
        try:
            decoded = raw.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise HTTPException(422, "CSV must use UTF-8 encoding") from exc
        reader = csv.DictReader(io.StringIO(decoded))
        if not reader.fieldnames or any(not name or not name.strip() for name in reader.fieldnames):
            raise HTTPException(422, "CSV must have non-empty column headers")
        if len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise HTTPException(422, "CSV column headers must be unique")
        return list(itertools.islice(reader, MAX_ROWS + 1)), "csv"
    if suffix == "xlsx":
        try:
            workbook = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
            sheet = workbook.active
            values = sheet.iter_rows(values_only=True)
            headers = [str(v).strip() if v is not None else "" for v in next(values, ())]
            if not headers or any(not name for name in headers) or len(set(headers)) != len(headers):
                raise HTTPException(422, "XLSX must have unique, non-empty column headers")
            rows = [dict(zip(headers, row)) for row in itertools.islice(values, MAX_ROWS + 1)]
            workbook.close()
            return rows, "xlsx"
        except Exception as exc:
            raise HTTPException(422, "Invalid XLSX workbook") from exc
    raise HTTPException(415, "Only .csv and .xlsx files are supported")


def _cell(value):
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value).strip()


@router.get("/summary")
def collection_summary(user=Depends(require_permissions("banking.read"))):
    with db_session(user["tenant"]) as db:
        counts = {}
        for key, table in (("accounts", "banking_accounts"), ("transactions", "banking_transactions"),
                           ("compliance_cases", "compliance_cases"), ("support_tickets", "support_tickets"),
                           ("risk_assessments", "risk_assessments"), ("fraud_cases", "fraud_cases")):
            counts[key] = db.execute(text(f"SELECT count(*) FROM {table} WHERE tenant_id=:tenant"),
                                     {"tenant": user["tenant"]}).scalar_one()
        jobs = db.execute(text("""
            SELECT id,data_type,source_name,source_format,status,rows_total,rows_created,
                   rows_skipped,created_at
            FROM data_import_jobs WHERE tenant_id=:tenant
            ORDER BY created_at DESC LIMIT 10
        """), {"tenant": user["tenant"]}).mappings().all()
    return {"counts": counts, "recent_imports": [dict(row) for row in jobs]}


@router.post("/imports/{data_type}", status_code=202)
async def import_file(data_type: str, file: UploadFile = File(...),
                      user=Depends(require_permissions("banking.write"))):
    if data_type not in {"accounts", "transactions"}:
        raise HTTPException(404, "Unsupported import type")
    raw = await file.read(MAX_UPLOAD_BYTES + 1)
    if not raw or len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "Upload must be between 1 byte and 5 MiB")
    rows, file_format = _read_rows(raw, file.filename or "")
    if not rows or len(rows) > MAX_ROWS:
        raise HTTPException(422, "File must contain between 1 and 5000 data rows")
    required = ({"external_ref", "account_type", "currency"} if data_type == "accounts" else
                {"external_ref", "account_ref", "amount", "currency", "direction", "occurred_at", "channel"})
    headers = set(rows[0].keys())
    if not required.issubset(headers):
        raise HTTPException(422, "Missing required columns: " + ", ".join(sorted(required - headers)))

    job_id = str(uuid.uuid4())
    created = skipped = 0
    errors = []
    with db_session(user["tenant"]) as db:
        for index, raw_row in enumerate(rows, start=2):
            row = {str(k).strip(): _cell(v) for k, v in raw_row.items() if k is not None}
            try:
                if data_type == "accounts":
                    ref, account_type, currency = row["external_ref"], row["account_type"], row["currency"].upper()
                    if (not ref or len(ref) > 120 or not 2 <= len(account_type) <= 40
                            or not re.fullmatch(r"[A-Z]{3}", currency)):
                        raise ValueError("invalid external_ref, account_type or currency")
                    result = db.execute(text("""
                      INSERT INTO banking_accounts(id,tenant_id,external_ref,account_type,currency,metadata,created_by)
                      VALUES (:id,:tenant,:ref,:type,:currency,CAST(:metadata AS jsonb),:actor)
                      ON CONFLICT (tenant_id,external_ref) DO NOTHING RETURNING id
                    """), {"id": str(uuid.uuid4()), "tenant": user["tenant"], "ref": ref,
                           "type": account_type, "currency": currency,
                           "metadata": json.dumps({"source": "file_import", "import_job_id": job_id}),
                           "actor": user["sub"]}).scalar_one_or_none()
                else:
                    ref, account_ref = row["external_ref"], row["account_ref"]
                    amount = Decimal(row["amount"])
                    occurred = datetime.fromisoformat(row["occurred_at"].replace("Z", "+00:00"))
                    currency, direction = row["currency"].upper(), row["direction"].lower()
                    if (not ref or len(ref) > 120 or amount <= 0 or amount > Decimal("9999999999999999.9999")
                            or not re.fullmatch(r"[A-Z]{3}", currency)
                            or direction not in {"debit", "credit"}
                            or not 2 <= len(row["channel"]) <= 40
                            or occurred.tzinfo is None):
                        raise ValueError("invalid transaction reference, amount, currency or direction")
                    account = db.execute(text("""
                      SELECT id,currency,status FROM banking_accounts
                      WHERE tenant_id=:tenant AND external_ref=:ref
                    """), {"tenant": user["tenant"], "ref": account_ref}).mappings().first()
                    if not account or account["status"] != "active" or account["currency"] != currency:
                        raise ValueError("account_ref not found, inactive or currency mismatch")
                    result = db.execute(text("""
                      INSERT INTO banking_transactions
                        (id,tenant_id,account_id,external_ref,amount,currency,direction,occurred_at,
                         channel,counterparty_ref,metadata,created_by)
                      VALUES (:id,:tenant,:account,:ref,:amount,:currency,:direction,:occurred,
                              :channel,:counterparty,CAST(:metadata AS jsonb),:actor)
                      ON CONFLICT (tenant_id,external_ref) DO NOTHING RETURNING id
                    """), {"id": str(uuid.uuid4()), "tenant": user["tenant"], "account": account["id"],
                           "ref": ref, "amount": amount, "currency": currency, "direction": direction,
                           "occurred": occurred, "channel": row["channel"],
                           "counterparty": row.get("counterparty_ref") or None,
                           "metadata": json.dumps({"source": "file_import", "import_job_id": job_id}),
                           "actor": user["sub"]}).scalar_one_or_none()
                if result is None:
                    skipped += 1
                else:
                    created += 1
            except (KeyError, ValueError, InvalidOperation, TypeError) as exc:
                if len(errors) < 100:
                    errors.append({"row": index, "reason": str(exc)[:240]})
                skipped += 1
        status = "completed_with_errors" if errors else "completed"
        db.execute(text("""
          INSERT INTO data_import_jobs
            (id,tenant_id,data_type,source_name,source_format,status,rows_total,rows_created,rows_skipped,error_summary,created_by)
          VALUES (:id,:tenant,:type,:name,:format,:status,:total,:created,:skipped,CAST(:errors AS jsonb),:actor)
        """), {"id": job_id, "tenant": user["tenant"], "type": data_type,
               "name": (file.filename or "upload")[:255], "format": file_format, "status": status,
               "total": len(rows), "created": created, "skipped": skipped,
               "errors": json.dumps(errors), "actor": user["sub"]})
        audit_event("data.import.completed", user["sub"], user["tenant"],
                    {"job_id": job_id, "data_type": data_type, "format": file_format,
                     "rows_total": len(rows), "rows_created": created, "rows_skipped": skipped}, db=db)
    return {"job_id": job_id, "data_type": data_type, "status": status,
            "rows_total": len(rows), "rows_created": created, "rows_skipped": skipped,
            "errors": errors}
