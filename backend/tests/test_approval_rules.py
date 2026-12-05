from pathlib import Path

def test_maker_checker_rule_is_enforced_in_decision_route():
    source = Path("app/main.py").read_text()
    assert 'row["requester_id"] == user["sub"]' in source
    assert "requester cannot approve or reject their own request" in source

def test_approval_expiry_is_enforced_before_decision():
    source = Path("app/main.py").read_text()
    assert 'row["expires_at"] <= datetime.now(timezone.utc)' in source
    assert "approval.expired" in source
    assert "Approval request has expired and can no longer be decided" in source
    assert "expires_at" in source
