"""Safety and fixture validation tests for the durable ten-bank demo portfolio."""
import pytest
from types import SimpleNamespace
from app.scripts import seed_multi_bank_portfolio as seeder


def test_portfolio_fixtures_have_expected_distribution_and_safety_gates():
    portfolio, banks = seeder.load_and_validate_fixtures()
    assert len(banks["banks"]) == 10
    assert len(portfolio["customers"]) == 100
    assert len(portfolio["loans"]) == 40
    assert len(portfolio["letters_of_credit"]) == 25
    assert portfolio["summary"]["customers_in_all_10_banks"] == 20
    assert portfolio["summary"]["customers_in_multiple_banks"] == 50
    assert portfolio["summary"]["customers_in_one_bank"] == 30
    assert all(row["issuance_enabled"] is False for row in portfolio["letters_of_credit"])
    assert all(row["decision_policy"] == "HUMAN_REVIEW_REQUIRED" for row in portfolio["loans"])


def test_multi_bank_seed_requires_explicit_opt_in(monkeypatch):
    monkeypatch.setattr(seeder, "settings", SimpleNamespace(environment="development"))
    monkeypatch.delenv("ENABLE_MULTI_BANK_DEMO_SEED", raising=False)
    with pytest.raises(RuntimeError, match="explicitly enable"):
        seeder.seed_multi_bank_demo_portfolio()


def test_multi_bank_seed_refuses_production_even_when_enabled(monkeypatch):
    monkeypatch.setattr(seeder, "settings", SimpleNamespace(environment="production"))
    monkeypatch.setenv("ENABLE_MULTI_BANK_DEMO_SEED", "true")
    with pytest.raises(RuntimeError, match="disabled in production"):
        seeder.seed_multi_bank_demo_portfolio()


def test_portfolio_migration_enforces_rls_composite_tenant_foreign_keys_and_write_gates():
    from pathlib import Path
    migration = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0020_durable_multibank_portfolio.py"
    source = migration.read_text(encoding="utf-8")
    for table in ("demo_portfolio_customers", "demo_portfolio_accounts",
                  "demo_portfolio_loans", "demo_portfolio_letters_of_credit"):
        assert f"CREATE TABLE {table}" in source
        assert f"'{table}'" in source
    assert "ENABLE ROW LEVEL SECURITY" in source
    assert "FORCE ROW LEVEL SECURITY" in source
    assert "FOREIGN KEY(tenant_id, customer_id)" in source
    assert "HUMAN_REVIEW_REQUIRED" in source
    assert "CHECK(issuance_enabled = FALSE)" in source
