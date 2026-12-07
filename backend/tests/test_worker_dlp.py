import pytest

from app.ai.worker import prepare_index_chunks


def test_worker_redacts_credentials_before_creating_index_chunks():
    source = (
        "Policy note for the demo institution. "
        "Contact demo.user@example.test. "
        "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.secretvalue. "
        "Bangladesh contact ০১৭১২৩৪৫৬৭৮. NID: 1234567890. Account number: 1234-5678-9012."
    )
    chunks = prepare_index_chunks(source)
    indexed_text = " ".join(chunks)

    assert "demo.user@example.test" not in indexed_text
    assert "eyJhbGciOiJIUzI1NiJ9.secretvalue" not in indexed_text
    assert "০১৭১২৩৪৫৬৭৮" not in indexed_text
    assert "[REDACTED_EMAIL]" in indexed_text
    assert "[REDACTED_BEARER_TOKEN]" in indexed_text
    assert "[REDACTED_PHONE]" in indexed_text
    assert "1234567890" not in indexed_text
    assert "1234-5678-9012" not in indexed_text
    assert "[REDACTED_NATIONAL_ID]" in indexed_text
    assert "[REDACTED_ACCOUNT_NUMBER]" in indexed_text


def test_worker_preserves_non_sensitive_text_and_chunk_contract():
    source = "A routine policy paragraph with no identifiers or credentials."
    assert prepare_index_chunks(source) == [source]


def test_worker_rejects_non_text_source():
    with pytest.raises(TypeError):
        prepare_index_chunks(None)
