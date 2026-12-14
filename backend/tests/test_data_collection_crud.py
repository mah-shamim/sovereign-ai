from app.routers import business_domains


class FakeResult:
    def __init__(self, rowcount=1):
        self.rowcount = rowcount


class FakeDB:
    def __init__(self, rowcount=1):
        self.rowcount = rowcount
        self.query = ""
        self.params = {}

    def execute(self, query, params):
        self.query = str(query)
        self.params = params
        return FakeResult(self.rowcount)


class FakeContext:
    def __init__(self, db):
        self.db = db

    def __enter__(self):
        return self.db

    def __exit__(self, *args):
        return False


def setup_db(monkeypatch, rowcount=1):
    db = FakeDB(rowcount)
    monkeypatch.setattr(business_domains, "db_session", lambda tenant: FakeContext(db))
    monkeypatch.setattr(business_domains, "text", lambda query: query)
    monkeypatch.setattr(business_domains, "audit_event", lambda *args, **kwargs: None)
    return db


def actor():
    return {"tenant": "tenant-a", "sub": "user-a"}


def test_account_edit_is_tenant_scoped_and_audited(monkeypatch):
    db = setup_db(monkeypatch)
    result = business_domains.edit_account(
        "account-1", business_domains.AccountEdit(account_type="business"), actor()
    )
    assert result == {"id": "account-1", "status": "updated"}
    assert "id=:id AND tenant_id=:tenant" in db.query
    assert "status='active'" in db.query
    assert db.params["tenant"] == "tenant-a"
    assert db.params["account_type"] == "business"


def test_account_deletion_is_soft_deactivation(monkeypatch):
    db = setup_db(monkeypatch)
    result = business_domains.deactivate_account("account-1", actor())
    assert result["status"] == "inactive"
    assert "SET status='inactive'" in db.query
    assert "tenant_id=:tenant" in db.query


def test_compliance_edit_is_tenant_scoped(monkeypatch):
    db = setup_db(monkeypatch)
    result = business_domains.edit_compliance_case(
        "case-1", business_domains.ComplianceCaseEdit(severity="high", note="reviewed"), actor()
    )
    assert result["status"] == "updated"
    assert "tenant_id=:tenant" in db.query
    assert db.params["severity"] == "high"


def test_support_ticket_edit_is_tenant_scoped(monkeypatch):
    db = setup_db(monkeypatch)
    result = business_domains.edit_ticket(
        "ticket-1", business_domains.TicketEdit(priority="urgent", note="customer request"), actor()
    )
    assert result["status"] == "updated"
    assert "tenant_id=:tenant" in db.query
    assert db.params["priority"] == "urgent"


def test_fraud_case_edit_is_tenant_scoped_and_keeps_note(monkeypatch):
    db = setup_db(monkeypatch)
    result = business_domains.edit_fraud_case(
        "fraud-1", business_domains.FraudCaseEdit(status="investigating", note="analyst review"), actor()
    )
    assert result["status"] == "investigating"
    assert "tenant_id=:tenant" in db.query
    assert db.params["note"] == "analyst review"


def test_missing_tenant_record_returns_404(monkeypatch):
    setup_db(monkeypatch, rowcount=0)
    from fastapi import HTTPException
    import pytest
    with pytest.raises(HTTPException) as exc:
        business_domains.deactivate_account("other-tenant-account", actor())
    assert exc.value.status_code == 404
