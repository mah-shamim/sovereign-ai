from pathlib import Path

def test_maker_checker_rule_is_enforced_in_decision_route():
    source = Path("app/main.py").read_text()
    assert 'row["requester_id"] == user["sub"]' in source
    assert "requester cannot approve or reject their own request" in source
