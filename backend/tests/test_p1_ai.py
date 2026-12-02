import pytest
from fastapi import HTTPException
from app.ai.rag import chunk_text,extract_text

def test_chunking_overlaps_adjacent_chunks():
    source=("Private institutional knowledge. " * 100).strip()
    chunks=chunk_text(source,size=300,overlap=40)
    assert len(chunks)>1
    assert chunks[0][-30:] in chunks[1]

def test_unsupported_upload_rejected():
    with pytest.raises(HTTPException) as exc:
        extract_text("payload.exe","application/octet-stream",b"not safe")
    assert exc.value.status_code==415

def test_utf8_bangla_text_extraction():
    assert extract_text("policy.txt","text/plain","নীতিমালা".encode())=="নীতিমালা"

def test_empty_chunks():
    assert chunk_text("   ")==[]
