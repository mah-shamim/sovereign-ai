from fastapi import HTTPException

from app.routers import business_domains


class FakeResult:
    def __init__(self, row):
        self.row = row

    def mappings(self):
        return self

    def first(self):
        return self.row


class FakeDB:
    def __init__(self, row):
        self.row = row
        self.query = ""
        self.params = {}

    def execute(self, query, params):
        self.query = query
        self.params = params
        return FakeResult(self.row)


class FakeDBContext:
    def __init__(self, db):
        self.db = db

    def __enter__(self):
        return self.db

    def __exit__(self, exc_type, exc, traceback):
        return False


def install_db(monkeypatch, row):
    db = FakeDB(row)
    monkeypatch.setattr(business_domains, "db_session", lambda tenant: FakeDBContext(db))
    monkeypatch.setattr(business_domains, "text", lambda query: query)
    return db


def test_fraud_detail_is_tenant_scoped_and_includes_linked_transaction(monkeypatch):
    row = {
        "id": "case-1",
        "transaction_ref": "SDB-TXN-2026-0004",
        "risk_score": 72,
        "reasons": ["Synthetic pattern for analyst training"],
        "status": "investigating",
        "linked_transaction_id": "tx-1",
        "transaction_amount": 12500,
    }
    db = install_db(monkeypatch, row)

    result = business_domains.get_fraud_case(
        "case-1", {"tenant": "tenant-a", "sub": "analyst-a"}
    )

    assert result == row
    assert db.params == {"id": "case-1", "tenant": "tenant-a"}
    assert "fc.tenant_id=:tenant" in db.query
    assert "t.tenant_id=fc.tenant_id" in db.query
    assert "LEFT JOIN banking_transactions" in db.query


def test_fraud_detail_returns_404_when_case_is_not_in_tenant(monkeypatch):
    install_db(monkeypatch, None)

    try:
        business_domains.get_fraud_case(
            "case-1", {"tenant": "tenant-b", "sub": "analyst-b"}
        )
        assert False, "Expected tenant-scoped 404"
    except HTTPException as exc:
        assert exc.status_code == 404


def test_risk_detail_is_tenant_scoped_and_returns_review_metadata(monkeypatch):
    row = {
        "id": "risk-1",
        "subject_ref": "SDB-DEMO-TXN-00001",
        "risk_domain": "transactional",
        "score": 37,
        "validation_status": "unvalidated",
        "human_decision": "pending",
        "reviewer_note": None,
    }
    db = install_db(monkeypatch, row)

    result = business_domains.get_risk_assessment(
        "risk-1", {"tenant": "tenant-a", "sub": "analyst-a"}
    )

    assert result == row
    assert db.params == {"id": "risk-1", "tenant": "tenant-a"}
    assert "WHERE id=:id AND tenant_id=:tenant" in db.query
    assert "reviewer_note" in db.query
    assert "validation_status" in db.query


def test_risk_detail_returns_404_when_assessment_is_not_in_tenant(monkeypatch):
    install_db(monkeypatch, None)

    try:
        business_domains.get_risk_assessment(
            "risk-1", {"tenant": "tenant-b", "sub": "analyst-b"}
        )
        assert False, "Expected tenant-scoped 404"
    except HTTPException as exc:
        assert exc.status_code == 404
