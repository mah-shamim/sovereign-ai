from app.services.risk import score_transaction

def test_high_value_foreign_transaction_flagged():
    score, reasons = score_transaction({"amount":800000,"country":"US","channel":"unverified"})
    assert score >= 40
    assert len(reasons) >= 2

def test_small_local_verified_transaction_low_score():
    score, reasons = score_transaction({"amount":1000,"country":"BD","channel":"card"})
    assert score == 0
    assert reasons == []
