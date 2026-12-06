"""Regression checks for the synthetic Sovereign Demo Bank portfolio."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_demo_seed_targets_at_least_100_accounts_and_200_transactions():
    seed = (ROOT / "app/scripts/seed_demo.py").read_text()
    assert "range(1, 101)" in seed
    # Six original showcase transactions + 194 generated transactions = 200.
    assert "range(1, 195)" in seed
    assert 'counts["generated_transactions_target"] = 194' in seed
    assert "SYNTHETIC_DEMO_ONLY" in seed
    assert "environment == \"production\"" in seed


def test_demo_seed_covers_compliance_risk_fraud_lending_and_trade_finance():
    seed = (ROOT / "app/scripts/seed_demo.py").read_text()
    for marker in (
        "generated_compliance_cases_created",
        "risk_assessments_created_bulk",
        "fraud_cases_created_bulk",
        "loan_applications_created",
        "letters_of_credit_created",
        "investigations_created",
    ):
        assert marker in seed


def test_lending_trade_and_investigation_tables_are_tenant_isolated():
    migration = (ROOT / "migrations/versions/0017_demo_lending_trade.py").read_text()
    assert 'revision = "0017_demo_lending_trade"' in migration
    assert 'down_revision = "0016_global_sanctions_screening"' in migration
    for table in ("loan_applications", "letters_of_credit", "investigations"):
        assert f"CREATE TABLE {table}" in migration
        assert f"'{table}'" in migration
    assert "ENABLE ROW LEVEL SECURITY" in migration
    assert "FORCE ROW LEVEL SECURITY" in migration
    assert "issued_pending_human" in migration
    assert "approved_pending_human" in migration
