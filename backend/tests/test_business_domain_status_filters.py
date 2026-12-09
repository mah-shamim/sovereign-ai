from app.routers.business_domains import _optional_status_filter


def test_optional_status_filter_omits_null_parameter():
    query, params = _optional_status_filter(
        "SELECT * FROM support_tickets WHERE tenant_id=:tenant",
        {"tenant": "demo-bank", "limit": 100},
        None,
    )

    assert "status" not in params
    assert "status=:status" not in query
    assert params == {"tenant": "demo-bank", "limit": 100}


def test_optional_status_filter_adds_supplied_status():
    query, params = _optional_status_filter(
        "SELECT * FROM compliance_cases WHERE tenant_id=:tenant",
        {"tenant": "demo-bank", "limit": 100},
        "open",
    )

    assert "AND status=:status" in query
    assert params["status"] == "open"
    assert params["tenant"] == "demo-bank"
