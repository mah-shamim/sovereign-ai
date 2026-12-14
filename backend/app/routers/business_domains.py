"""Institutional business-domain APIs. Advisory workflows only; no autonomous money movement."""
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.core.audit import audit_event
from app.core.db import db_session
from app.core.security import require_permissions

router = APIRouter(prefix="/api/v1", tags=["Banking / Compliance / Support / Risk"])

class AccountCreate(BaseModel):
    external_ref: str = Field(min_length=1, max_length=120)
    account_type: str = Field(min_length=2, max_length=40)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    metadata: dict = Field(default_factory=dict)

class TransactionCreate(BaseModel):
    external_ref: str = Field(min_length=1, max_length=120)
    account_id: str = Field(min_length=1, max_length=64)
    amount: Decimal = Field(gt=0, max_digits=20, decimal_places=4)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    direction: Literal["debit", "credit"]
    occurred_at: datetime
    channel: str = Field(min_length=2, max_length=40)
    counterparty_ref: str | None = Field(default=None, max_length=120)
    metadata: dict = Field(default_factory=dict)

class StatementIn(BaseModel):
    data_classification: Literal["SYNTHETIC_DEMO_ONLY"]
    statement_id: str = Field(min_length=1, max_length=120)
    account_ref: str = Field(min_length=1, max_length=128)
    statement_date: date
    currency: Literal["BDT"]
    opening_balance: Decimal = Field(ge=0, max_digits=20, decimal_places=2)
    closing_balance: Decimal = Field(ge=0, max_digits=20, decimal_places=2)
    transactions: list[dict] = Field(default_factory=list, max_length=500)


class ComplianceCaseCreate(BaseModel):
    case_type: Literal["kyc", "aml", "sanctions", "pep", "regulatory"]
    subject_ref: str = Field(min_length=1, max_length=120)
    severity: Literal["low", "medium", "high", "critical"] = "medium"
    summary: str = Field(min_length=5, max_length=5000)
    evidence: list[dict] = Field(default_factory=list, max_length=100)

class CaseStatusUpdate(BaseModel):
    status: Literal["open", "investigating", "escalated", "closed", "dismissed"]
    note: str = Field(default="", max_length=2000)

class TicketCreate(BaseModel):
    customer_ref: str = Field(min_length=1, max_length=120)
    channel: Literal["web", "email", "phone", "branch", "whatsapp", "api"]
    subject: str = Field(min_length=3, max_length=240)
    description: str = Field(min_length=5, max_length=10000)
    priority: Literal["low", "normal", "high", "urgent"] = "normal"

class TicketUpdate(BaseModel):
    status: Literal["open", "assigned", "pending_customer", "resolved", "closed"]
    priority: Literal["low", "normal", "high", "urgent"] | None = None
    note: str = Field(default="", max_length=2000)

class RiskAssessmentCreate(BaseModel):
    subject_type: Literal["customer", "account", "transaction", "portfolio", "institution"]
    subject_ref: str = Field(min_length=1, max_length=120)
    risk_domain: Literal["credit", "operational", "liquidity", "market", "transactional"]
    score: Decimal = Field(ge=0, le=100, max_digits=6, decimal_places=2)
    rating: Literal["low", "medium", "high", "critical", "unrated"]
    reasons: list[str] = Field(default_factory=list, max_length=100)
    model_version: str = Field(min_length=1, max_length=120)

class RiskReview(BaseModel):
    decision: Literal["accepted", "overridden", "rejected"]
    note: str = Field(min_length=3, max_length=2000)

class FraudCaseCreate(BaseModel):
    transaction_ref: str = Field(min_length=1, max_length=120)
    risk_score: Decimal = Field(ge=0, le=100, max_digits=6, decimal_places=2)
    reasons: list[str] = Field(default_factory=list, max_length=100)

class FraudCaseUpdate(BaseModel):
    status: Literal["open", "investigating", "escalated", "confirmed", "false_positive", "closed"]
    note: str = Field(min_length=3, max_length=2000)

def _list(db, query: str, params: dict):
    rows = db.execute(text(query), params).mappings().all()
    return {"items": [dict(row) for row in rows]}


def _optional_status_filter(query: str, params: dict, status: str | None):
    """Add a status predicate only when a status filter was supplied.

    Avoid binding NULL to a PostgreSQL parameter used only by IS NULL:
    PostgreSQL cannot infer that parameter's type in that expression.
    """
    if status is not None:
        query += " AND status=:status"
        params["status"] = status
    return query, params

@router.post("/banking/accounts", status_code=201)
def create_account(data: AccountCreate, user=Depends(require_permissions("banking.write"))):
    account_id = str(uuid4())
    with db_session(user["tenant"]) as db:
        db.execute(text("""INSERT INTO banking_accounts
          (id,tenant_id,external_ref,account_type,currency,metadata,created_by)
          VALUES (:id,:tenant,:ref,:type,:currency,CAST(:metadata AS jsonb),:actor)"""),
          {"id": account_id, "tenant": user["tenant"], "ref": data.external_ref,
           "type": data.account_type, "currency": data.currency,
           "metadata": __import__("json").dumps(data.metadata), "actor": user["sub"]})
        audit_event("banking.account.created", user["sub"], user["tenant"],
                    {"account_id": account_id, "external_ref": data.external_ref}, db=db)
    return {"id": account_id, "status": "active"}

@router.get("/banking/accounts")
def list_accounts(limit: int = Query(default=100, ge=1, le=500),
                  user=Depends(require_permissions("banking.read"))):
    with db_session(user["tenant"]) as db:
        return _list(db, """SELECT id,external_ref,account_type,currency,status,created_at
          FROM banking_accounts WHERE tenant_id=:tenant ORDER BY created_at DESC LIMIT :limit""",
          {"tenant": user["tenant"], "limit": limit})

@router.post("/banking/transactions", status_code=201)
def create_transaction(data: TransactionCreate, user=Depends(require_permissions("banking.write"))):
    tx_id = str(uuid4())
    with db_session(user["tenant"]) as db:
        account = db.execute(text("SELECT id,currency,status FROM banking_accounts WHERE id=:id AND tenant_id=:tenant"),
                              {"id": data.account_id, "tenant": user["tenant"]}).mappings().first()
        if not account:
            raise HTTPException(404, "Account not found")
        if account["status"] != "active":
            raise HTTPException(409, "Transactions cannot be recorded against an inactive account")
        if account["currency"] != data.currency:
            raise HTTPException(422, "Transaction currency must match the account currency")
        inserted = db.execute(text("""INSERT INTO banking_transactions
          (id,tenant_id,account_id,external_ref,amount,currency,direction,occurred_at,channel,counterparty_ref,metadata,created_by)
          VALUES (:id,:tenant,:account,:ref,:amount,:currency,:direction,:occurred,:channel,:counterparty,CAST(:metadata AS jsonb),:actor)
          ON CONFLICT (tenant_id,external_ref) DO NOTHING
          RETURNING id"""),
          {"id": tx_id, "tenant": user["tenant"], "account": data.account_id,
           "ref": data.external_ref, "amount": data.amount, "currency": data.currency,
           "direction": data.direction, "occurred": data.occurred_at,
           "channel": data.channel, "counterparty": data.counterparty_ref,
           "metadata": __import__("json").dumps(data.metadata), "actor": user["sub"]}).scalar_one_or_none()
        if inserted is None:
            replay_id = db.execute(text("""SELECT id FROM banking_transactions
              WHERE tenant_id=:tenant AND external_ref=:ref
                AND account_id=:account AND amount=:amount AND currency=:currency
                AND direction=:direction AND occurred_at=:occurred AND channel=:channel
                AND counterparty_ref IS NOT DISTINCT FROM :counterparty
                AND metadata=CAST(:metadata AS jsonb)"""),
              {"tenant": user["tenant"], "ref": data.external_ref, "account": data.account_id,
               "amount": data.amount, "currency": data.currency, "direction": data.direction,
               "occurred": data.occurred_at, "channel": data.channel,
               "counterparty": data.counterparty_ref,
               "metadata": __import__("json").dumps(data.metadata)}).scalar_one_or_none()
            if replay_id is not None:
                return {"id": replay_id, "status": "recorded", "idempotent_replay": True}
            raise HTTPException(409, "External transaction reference already exists with different transaction data")
        audit_event("banking.transaction.recorded", user["sub"], user["tenant"],
                    {"transaction_id": tx_id, "account_id": data.account_id, "direction": data.direction}, db=db)
    return {"id": tx_id, "status": "recorded", "idempotent_replay": False}

@router.post("/banking/statements/ingest", status_code=202)
def ingest_statement(data: StatementIn, user=Depends(require_permissions("banking.write"))):
    """Persist a synthetic source statement for human review; never post or reconcile automatically."""
    from app.services.banker_statement_ingestion import ingest_synthetic_statement
    payload = {"bank_id": user["tenant"], **data.model_dump(mode="json")}
    try:
        result = ingest_synthetic_statement(user["tenant"], payload)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    if result["inserted"]:
        with db_session(user["tenant"]) as db:
            audit_event("banking.statement.ingested", user["sub"], user["tenant"],
                        {"statement_id": result["statement_id"],
                         "transaction_count": result["transaction_count"],
                         "status": result["status"]}, db=db)
    return result


@router.get("/banking/statements")
def list_ingested_statements(limit: int = Query(default=100, ge=1, le=500),
                              user=Depends(require_permissions("banking.read"))):
    with db_session(user["tenant"]) as db:
        return _list(db, """SELECT source_statement_id,account_ref,statement_date,currency,
          opening_balance,closing_balance,transaction_count,status,received_at
          FROM banker_ingested_statements WHERE tenant_id=:tenant
          ORDER BY received_at DESC LIMIT :limit""",
          {"tenant": user["tenant"], "limit": limit})


@router.get("/banking/transactions")
def list_transactions(limit: int = Query(default=100, ge=1, le=500),
                      user=Depends(require_permissions("banking.read"))):
    with db_session(user["tenant"]) as db:
        return _list(db, """SELECT id,account_id,external_ref,amount,currency,direction,occurred_at,channel,created_at
          FROM banking_transactions WHERE tenant_id=:tenant ORDER BY occurred_at DESC LIMIT :limit""",
          {"tenant": user["tenant"], "limit": limit})

@router.post("/compliance/cases", status_code=201)
def create_compliance_case(data: ComplianceCaseCreate, user=Depends(require_permissions("compliance.write"))):
    case_id = str(uuid4())
    with db_session(user["tenant"]) as db:
        db.execute(text("""INSERT INTO compliance_cases
          (id,tenant_id,case_type,subject_ref,severity,summary,evidence,created_by)
          VALUES (:id,:tenant,:type,:subject,:severity,:summary,CAST(:evidence AS jsonb),:actor)"""),
          {"id": case_id, "tenant": user["tenant"], "type": data.case_type,
           "subject": data.subject_ref, "severity": data.severity, "summary": data.summary,
           "evidence": __import__("json").dumps(data.evidence), "actor": user["sub"]})
        audit_event("compliance.case.created", user["sub"], user["tenant"],
                    {"case_id": case_id, "case_type": data.case_type, "severity": data.severity}, db=db)
    return {"id": case_id, "status": "open"}

@router.get("/compliance/cases")
def list_compliance_cases(status: str | None = None, limit: int = Query(default=100, ge=1, le=500),
                          user=Depends(require_permissions("compliance.read"))):
    if status and status not in {"open", "investigating", "escalated", "closed", "dismissed"}:
        raise HTTPException(422, "Invalid compliance case status")
    query = """SELECT id,case_type,subject_ref,severity,status,summary,assigned_to,created_at,updated_at
          FROM compliance_cases WHERE tenant_id=:tenant"""
    query, params = _optional_status_filter(
        query, {"tenant": user["tenant"], "limit": limit}, status
    )
    query += " ORDER BY created_at DESC LIMIT :limit"
    with db_session(user["tenant"]) as db:
        return _list(db, query, params)

@router.patch("/compliance/cases/{case_id}")
def update_compliance_case(case_id: str, data: CaseStatusUpdate,
                           user=Depends(require_permissions("compliance.write"))):
    with db_session(user["tenant"]) as db:
        result = db.execute(text("""UPDATE compliance_cases SET status=:status,updated_at=now()
          WHERE id=:id AND tenant_id=:tenant"""),
          {"status": data.status, "id": case_id, "tenant": user["tenant"]})
        if result.rowcount != 1:
            raise HTTPException(404, "Compliance case not found")
        audit_event("compliance.case.status_changed", user["sub"], user["tenant"],
                    {"case_id": case_id, "status": data.status, "note": data.note}, db=db)
    return {"id": case_id, "status": data.status}

@router.post("/support/tickets", status_code=201)
def create_ticket(data: TicketCreate, user=Depends(require_permissions("support.write"))):
    ticket_id = str(uuid4())
    with db_session(user["tenant"]) as db:
        db.execute(text("""INSERT INTO support_tickets
          (id,tenant_id,customer_ref,channel,subject,description,priority,created_by)
          VALUES (:id,:tenant,:customer,:channel,:subject,:description,:priority,:actor)"""),
          {"id": ticket_id, "tenant": user["tenant"], "customer": data.customer_ref,
           "channel": data.channel, "subject": data.subject, "description": data.description,
           "priority": data.priority, "actor": user["sub"]})
        audit_event("support.ticket.created", user["sub"], user["tenant"],
                    {"ticket_id": ticket_id, "priority": data.priority, "channel": data.channel}, db=db)
    return {"id": ticket_id, "status": "open"}

@router.get("/support/tickets")
def list_tickets(status: str | None = None, limit: int = Query(default=100, ge=1, le=500),
                 user=Depends(require_permissions("support.read"))):
    if status and status not in {"open", "assigned", "pending_customer", "resolved", "closed"}:
        raise HTTPException(422, "Invalid ticket status")
    query = """SELECT id,customer_ref,channel,subject,priority,status,assigned_to,created_at,updated_at
          FROM support_tickets WHERE tenant_id=:tenant"""
    query, params = _optional_status_filter(
        query, {"tenant": user["tenant"], "limit": limit}, status
    )
    query += " ORDER BY created_at DESC LIMIT :limit"
    with db_session(user["tenant"]) as db:
        return _list(db, query, params)

@router.patch("/support/tickets/{ticket_id}")
def update_ticket(ticket_id: str, data: TicketUpdate, user=Depends(require_permissions("support.write"))):
    with db_session(user["tenant"]) as db:
        result = db.execute(text("""UPDATE support_tickets SET status=:status,
          priority=COALESCE(:priority,priority),updated_at=now()
          WHERE id=:id AND tenant_id=:tenant"""),
          {"status": data.status, "priority": data.priority, "id": ticket_id, "tenant": user["tenant"]})
        if result.rowcount != 1:
            raise HTTPException(404, "Support ticket not found")
        audit_event("support.ticket.updated", user["sub"], user["tenant"],
                    {"ticket_id": ticket_id, "status": data.status, "note": data.note}, db=db)
    return {"id": ticket_id, "status": data.status}

@router.post("/risk/assessments", status_code=201)
def create_risk_assessment(data: RiskAssessmentCreate, user=Depends(require_permissions("risk.write"))):
    assessment_id = str(uuid4())
    with db_session(user["tenant"]) as db:
        db.execute(text("""INSERT INTO risk_assessments
          (id,tenant_id,subject_type,subject_ref,risk_domain,score,rating,reasons,model_version,created_by)
          VALUES (:id,:tenant,:subject_type,:subject_ref,:domain,:score,:rating,CAST(:reasons AS jsonb),:model,:actor)"""),
          {"id": assessment_id, "tenant": user["tenant"], "subject_type": data.subject_type,
           "subject_ref": data.subject_ref, "domain": data.risk_domain, "score": data.score,
           "rating": data.rating, "reasons": __import__("json").dumps(data.reasons),
           "model": data.model_version, "actor": user["sub"]})
        audit_event("risk.assessment.created", user["sub"], user["tenant"],
                    {"assessment_id": assessment_id, "domain": data.risk_domain,
                     "model_version": data.model_version, "validation_status": "unvalidated"}, db=db)
    return {"id": assessment_id, "validation_status": "unvalidated",
            "human_decision": "pending", "decision_allowed": False,
            "notice": "Unvalidated advisory score. It must not drive an automated financial decision."}

@router.get("/risk/assessments")
def list_risk_assessments(limit: int = Query(default=100, ge=1, le=500),
                          user=Depends(require_permissions("risk.read"))):
    with db_session(user["tenant"]) as db:
        return _list(db, """SELECT id,subject_type,subject_ref,risk_domain,score,rating,model_version,
          validation_status,human_decision,created_at FROM risk_assessments
          WHERE tenant_id=:tenant ORDER BY created_at DESC LIMIT :limit""",
          {"tenant": user["tenant"], "limit": limit})

@router.get("/risk/assessments/{assessment_id}")
def get_risk_assessment(assessment_id: str,
                        user=Depends(require_permissions("risk.read"))):
    """Return the full tenant-scoped assessment and human-review record."""
    with db_session(user["tenant"]) as db:
        row = db.execute(text("""SELECT id,subject_type,subject_ref,risk_domain,score,rating,
          reasons,model_version,validation_status,human_decision,reviewer_id,reviewer_note,
          created_by,created_at
          FROM risk_assessments
          WHERE id=:id AND tenant_id=:tenant"""),
          {"id": assessment_id, "tenant": user["tenant"]}).mappings().first()
        if not row:
            raise HTTPException(404, "Risk assessment not found")
        return dict(row)


@router.post("/risk/assessments/{assessment_id}/review")
def review_risk_assessment(assessment_id: str, data: RiskReview,
                           user=Depends(require_permissions("risk.review"))):
    with db_session(user["tenant"]) as db:
        assessment = db.execute(text("""SELECT created_by,validation_status,human_decision
          FROM risk_assessments WHERE id=:id AND tenant_id=:tenant FOR UPDATE"""),
          {"id": assessment_id, "tenant": user["tenant"]}).mappings().first()
        if not assessment or assessment["human_decision"] != "pending":
            raise HTTPException(404, "Pending risk assessment not found")
        if assessment["created_by"] == user["sub"]:
            raise HTTPException(403, "Maker-checker rule: the assessment author cannot review their own assessment")
        if data.decision in {"accepted", "overridden"} and assessment["validation_status"] != "validated":
            raise HTTPException(409, "Only independently validated assessments may be accepted or overridden")
        db.execute(text("""UPDATE risk_assessments SET human_decision=:decision,
          reviewer_id=:reviewer,reviewer_note=:note WHERE id=:id AND tenant_id=:tenant"""),
          {"decision": data.decision, "reviewer": user["sub"], "note": data.note,
           "id": assessment_id, "tenant": user["tenant"]})
        audit_event("risk.assessment.reviewed", user["sub"], user["tenant"],
                    {"assessment_id": assessment_id, "decision": data.decision, "note": data.note}, db=db)
    return {"id": assessment_id, "human_decision": data.decision}

@router.post("/fraud/cases", status_code=201)
def create_fraud_case(data: FraudCaseCreate, user=Depends(require_permissions("fraud.cases.write"))):
    case_id = str(uuid4())
    with db_session(user["tenant"]) as db:
        db.execute(text("""INSERT INTO fraud_cases
          (id,tenant_id,transaction_ref,risk_score,reasons,created_by)
          VALUES (:id,:tenant,:reference,:score,CAST(:reasons AS jsonb),:actor)"""),
          {"id": case_id, "tenant": user["tenant"], "reference": data.transaction_ref,
           "score": data.risk_score, "reasons": __import__("json").dumps(data.reasons), "actor": user["sub"]})
        audit_event("fraud.case.created", user["sub"], user["tenant"],
                    {"case_id": case_id, "transaction_ref": data.transaction_ref}, db=db)
    return {"id": case_id, "status": "open"}

@router.get("/fraud/cases")
def list_fraud_cases(limit: int = Query(default=100, ge=1, le=500),
                     user=Depends(require_permissions("fraud.cases.read"))):
    with db_session(user["tenant"]) as db:
        return _list(db, """SELECT id,transaction_ref,risk_score,reasons,status,assigned_to,created_at,updated_at
          FROM fraud_cases WHERE tenant_id=:tenant ORDER BY created_at DESC LIMIT :limit""",
          {"tenant": user["tenant"], "limit": limit})

@router.get("/fraud/cases/{case_id}")
def get_fraud_case(case_id: str,
                   user=Depends(require_permissions("fraud.cases.read"))):
    """Return a tenant-scoped fraud case with a matching transaction, when available."""
    with db_session(user["tenant"]) as db:
        row = db.execute(text("""SELECT fc.id,fc.transaction_ref,fc.risk_score,fc.reasons,
          fc.status,fc.disposition_note,fc.assigned_to,fc.created_by,fc.created_at,fc.updated_at,
          t.id AS linked_transaction_id,t.account_id AS linked_account_id,
          t.amount AS transaction_amount,t.currency AS transaction_currency,
          t.direction AS transaction_direction,t.occurred_at AS transaction_occurred_at,
          t.channel AS transaction_channel,t.counterparty_ref
          FROM fraud_cases fc
          LEFT JOIN banking_transactions t
            ON t.tenant_id=fc.tenant_id AND t.external_ref=fc.transaction_ref
          WHERE fc.id=:id AND fc.tenant_id=:tenant"""),
          {"id": case_id, "tenant": user["tenant"]}).mappings().first()
        if not row:
            raise HTTPException(404, "Fraud investigation not found")
        return dict(row)


@router.patch("/fraud/cases/{case_id}")
def update_fraud_case(case_id: str, data: FraudCaseUpdate,
                      user=Depends(require_permissions("fraud.cases.write"))):
    with db_session(user["tenant"]) as db:
        result = db.execute(text("""UPDATE fraud_cases SET status=:status,disposition_note=:note,updated_at=now()
          WHERE id=:id AND tenant_id=:tenant"""),
          {"status": data.status, "note": data.note, "id": case_id, "tenant": user["tenant"]})
        if result.rowcount != 1:
            raise HTTPException(404, "Fraud case not found")
        audit_event("fraud.case.disposition_recorded", user["sub"], user["tenant"],
                    {"case_id": case_id, "status": data.status, "note": data.note}, db=db)
    return {"id": case_id, "status": data.status}


# CRUD extensions: mutable operational records are edited in place with an audit trail.
# Financial transactions and risk assessments remain immutable; corrections are new records/reviews.
class AccountEdit(BaseModel):
    account_type: str | None = Field(default=None, min_length=2, max_length=40)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    metadata: dict | None = None

class ComplianceCaseEdit(BaseModel):
    case_type: Literal["kyc", "aml", "sanctions", "pep", "regulatory"] | None = None
    subject_ref: str | None = Field(default=None, min_length=1, max_length=120)
    severity: Literal["low", "medium", "high", "critical"] | None = None
    summary: str | None = Field(default=None, min_length=5, max_length=5000)
    status: Literal["open", "investigating", "escalated", "closed", "dismissed"] | None = None
    note: str = Field(default="", max_length=2000)

class TicketEdit(BaseModel):
    customer_ref: str | None = Field(default=None, min_length=1, max_length=120)
    channel: Literal["web", "email", "phone", "branch", "whatsapp", "api"] | None = None
    subject: str | None = Field(default=None, min_length=3, max_length=240)
    description: str | None = Field(default=None, min_length=5, max_length=10000)
    priority: Literal["low", "normal", "high", "urgent"] | None = None
    status: Literal["open", "assigned", "pending_customer", "resolved", "closed"] | None = None
    note: str = Field(default="", max_length=2000)

class FraudCaseEdit(BaseModel):
    status: Literal["open", "investigating", "escalated", "confirmed", "false_positive", "closed"] | None = None
    note: str = Field(default="", min_length=3, max_length=2000)


@router.patch("/banking/accounts/{account_id}")
def edit_account(account_id: str, data: AccountEdit,
                 user=Depends(require_permissions("banking.write"))):
    values = data.model_dump(exclude_unset=True)
    if not values:
        raise HTTPException(422, "At least one editable field is required")
    assignments = []
    params = {"id": account_id, "tenant": user["tenant"]}
    if "account_type" in values:
        assignments.append("account_type=:account_type"); params["account_type"] = values["account_type"]
    if "currency" in values:
        assignments.append("currency=:currency"); params["currency"] = values["currency"]
    if "metadata" in values:
        assignments.append("metadata=CAST(:metadata AS jsonb)")
        params["metadata"] = __import__("json").dumps(values["metadata"])
    assignments.append("updated_at=now()")
    with db_session(user["tenant"]) as db:
        result = db.execute(text(f"UPDATE banking_accounts SET {', '.join(assignments)} WHERE id=:id AND tenant_id=:tenant AND status='active'"), params)
        if result.rowcount != 1:
            raise HTTPException(404, "Active account not found")
        audit_event("banking.account.updated", user["sub"], user["tenant"],
                    {"account_id": account_id, "changed_fields": sorted(values)}, db=db)
    return {"id": account_id, "status": "updated"}


@router.delete("/banking/accounts/{account_id}")
def deactivate_account(account_id: str, user=Depends(require_permissions("banking.write"))):
    with db_session(user["tenant"]) as db:
        result = db.execute(text("""UPDATE banking_accounts SET status='inactive',updated_at=now()
          WHERE id=:id AND tenant_id=:tenant AND status='active'"""),
          {"id": account_id, "tenant": user["tenant"]})
        if result.rowcount != 1:
            raise HTTPException(404, "Active account not found")
        audit_event("banking.account.deactivated", user["sub"], user["tenant"],
                    {"account_id": account_id}, db=db)
    return {"id": account_id, "status": "inactive"}


@router.put("/compliance/cases/{case_id}")
def edit_compliance_case(case_id: str, data: ComplianceCaseEdit,
                          user=Depends(require_permissions("compliance.write"))):
    values = data.model_dump(exclude_unset=True, exclude={"note"})
    if not values:
        raise HTTPException(422, "At least one case field is required")
    allowed = {"case_type", "subject_ref", "severity", "summary", "status"}
    assignments = [f"{key}=:{key}" for key in values if key in allowed]
    assignments.append("updated_at=now()")
    params = {**values, "id": case_id, "tenant": user["tenant"]}
    with db_session(user["tenant"]) as db:
        result = db.execute(text(f"UPDATE compliance_cases SET {', '.join(assignments)} WHERE id=:id AND tenant_id=:tenant"), params)
        if result.rowcount != 1:
            raise HTTPException(404, "Compliance case not found")
        audit_event("compliance.case.updated", user["sub"], user["tenant"],
                    {"case_id": case_id, "changed_fields": sorted(values), "note": data.note}, db=db)
    return {"id": case_id, "status": values.get("status", "updated")}


@router.delete("/compliance/cases/{case_id}")
def dismiss_compliance_case(case_id: str, user=Depends(require_permissions("compliance.write"))):
    with db_session(user["tenant"]) as db:
        result = db.execute(text("""UPDATE compliance_cases SET status='dismissed',updated_at=now()
          WHERE id=:id AND tenant_id=:tenant AND status NOT IN ('closed','dismissed')"""),
          {"id": case_id, "tenant": user["tenant"]})
        if result.rowcount != 1:
            raise HTTPException(404, "Open compliance case not found")
        audit_event("compliance.case.dismissed", user["sub"], user["tenant"],
                    {"case_id": case_id, "method": "soft_delete"}, db=db)
    return {"id": case_id, "status": "dismissed"}


@router.put("/support/tickets/{ticket_id}")
def edit_ticket(ticket_id: str, data: TicketEdit,
                user=Depends(require_permissions("support.write"))):
    values = data.model_dump(exclude_unset=True, exclude={"note"})
    if not values:
        raise HTTPException(422, "At least one ticket field is required")
    assignments = [f"{key}=:{key}" for key in values]
    assignments.append("updated_at=now()")
    with db_session(user["tenant"]) as db:
        result = db.execute(text(f"UPDATE support_tickets SET {', '.join(assignments)} WHERE id=:id AND tenant_id=:tenant"),
                            {**values, "id": ticket_id, "tenant": user["tenant"]})
        if result.rowcount != 1:
            raise HTTPException(404, "Support ticket not found")
        audit_event("support.ticket.updated", user["sub"], user["tenant"],
                    {"ticket_id": ticket_id, "changed_fields": sorted(values), "note": data.note}, db=db)
    return {"id": ticket_id, "status": values.get("status", "updated")}


@router.delete("/support/tickets/{ticket_id}")
def close_ticket(ticket_id: str, user=Depends(require_permissions("support.write"))):
    with db_session(user["tenant"]) as db:
        result = db.execute(text("""UPDATE support_tickets SET status='closed',updated_at=now()
          WHERE id=:id AND tenant_id=:tenant AND status <> 'closed'"""),
          {"id": ticket_id, "tenant": user["tenant"]})
        if result.rowcount != 1:
            raise HTTPException(404, "Open support ticket not found")
        audit_event("support.ticket.closed", user["sub"], user["tenant"],
                    {"ticket_id": ticket_id, "method": "soft_delete"}, db=db)
    return {"id": ticket_id, "status": "closed"}


@router.put("/fraud/cases/{case_id}")
def edit_fraud_case(case_id: str, data: FraudCaseEdit,
                    user=Depends(require_permissions("fraud.cases.write"))):
    with db_session(user["tenant"]) as db:
        result = db.execute(text("""UPDATE fraud_cases SET status=COALESCE(:status,status),
          disposition_note=:note,updated_at=now()
          WHERE id=:id AND tenant_id=:tenant"""),
          {"status": data.status, "note": data.note, "id": case_id, "tenant": user["tenant"]})
        if result.rowcount != 1:
            raise HTTPException(404, "Fraud case not found")
        audit_event("fraud.case.updated", user["sub"], user["tenant"],
                    {"case_id": case_id, "status": data.status, "note": data.note}, db=db)
    return {"id": case_id, "status": data.status or "updated"}


@router.delete("/fraud/cases/{case_id}")
def close_fraud_case(case_id: str, user=Depends(require_permissions("fraud.cases.write"))):
    with db_session(user["tenant"]) as db:
        result = db.execute(text("""UPDATE fraud_cases SET status='closed',
          disposition_note='Closed by authorized user; retained for audit.',updated_at=now()
          WHERE id=:id AND tenant_id=:tenant AND status <> 'closed'"""),
          {"id": case_id, "tenant": user["tenant"]})
        if result.rowcount != 1:
            raise HTTPException(404, "Open fraud case not found")
        audit_event("fraud.case.closed", user["sub"], user["tenant"],
                    {"case_id": case_id, "method": "soft_delete"}, db=db)
    return {"id": case_id, "status": "closed"}
