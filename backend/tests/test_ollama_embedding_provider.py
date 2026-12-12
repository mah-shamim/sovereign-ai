import asyncio

import pytest

from app.ai.providers import OllamaProvider


class FakeResponse:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self.payload = payload

    def json(self):
        return self.payload

    def raise_for_status(self):
        if self.status_code >= 400:
            import httpx
            raise httpx.HTTPStatusError(
                "request failed",
                request=httpx.Request("POST", "http://ollama:11434/test"),
                response=httpx.Response(self.status_code),
            )


class FakeAsyncClient:
    responses = []
    calls = []

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def post(self, url, json):
        self.calls.append((url, json))
        return self.responses.pop(0)


def test_embed_uses_current_ollama_endpoint(monkeypatch):
    FakeAsyncClient.calls = []
    FakeAsyncClient.responses = [
        FakeResponse(200, {"embeddings": [[0.1] * 768]}),
    ]
    monkeypatch.setattr("app.ai.providers.httpx.AsyncClient", FakeAsyncClient)

    vector = asyncio.run(OllamaProvider().embed("policy text"))

    assert len(vector) == 768
    assert FakeAsyncClient.calls == [
        (
            "http://ollama:11434/api/embed",
            {"model": "nomic-embed-text", "input": "policy text"},
        )
    ]


def test_embed_falls_back_to_legacy_endpoint_on_404(monkeypatch):
    FakeAsyncClient.calls = []
    FakeAsyncClient.responses = [
        FakeResponse(404, {"error": "not found"}),
        FakeResponse(200, {"embedding": [0.2] * 768}),
    ]
    monkeypatch.setattr("app.ai.providers.httpx.AsyncClient", FakeAsyncClient)

    vector = asyncio.run(OllamaProvider().embed("policy text"))

    assert len(vector) == 768
    assert FakeAsyncClient.calls == [
        (
            "http://ollama:11434/api/embed",
            {"model": "nomic-embed-text", "input": "policy text"},
        ),
        (
            "http://ollama:11434/api/embeddings",
            {"model": "nomic-embed-text", "prompt": "policy text"},
        ),
    ]


def test_embed_rejects_unexpected_vector_dimension(monkeypatch):
    FakeAsyncClient.responses = [
        FakeResponse(200, {"embeddings": [[0.1] * 384]}),
    ]
    monkeypatch.setattr("app.ai.providers.httpx.AsyncClient", FakeAsyncClient)

    with pytest.raises(ValueError, match="768 dimensions"):
        asyncio.run(OllamaProvider().embed("policy text"))
