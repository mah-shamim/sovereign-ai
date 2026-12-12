"""Local Ollama provider adapter."""
import os

import httpx


class OllamaProvider:
    def __init__(self):
        self.base_url = os.getenv("OLLAMA_URL", "http://ollama:11434").rstrip("/")
        self.chat_model = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")
        self.embedding_model = os.getenv("OLLAMA_EMBEDDING_MODEL", "nomic-embed-text")
        self.timeout = httpx.Timeout(120.0, connect=5.0)

    async def list_models(self):
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(f"{self.base_url}/api/tags")
            response.raise_for_status()
            return response.json().get("models", [])

    async def embed(self, value: str) -> list[float]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.base_url}/api/embed",
                json={"model": self.embedding_model, "input": value},
            )
            if response.status_code == 404:
                # Older Ollama releases expose the legacy single-prompt endpoint.
                response = await client.post(
                    f"{self.base_url}/api/embeddings",
                    json={"model": self.embedding_model, "prompt": value},
                )
                response.raise_for_status()
                vector = response.json().get("embedding") or []
            else:
                response.raise_for_status()
                vectors = response.json().get("embeddings") or []
                vector = vectors[0] if vectors else []

            if len(vector) != 768:
                raise ValueError("Embedding model must return exactly 768 dimensions")
            return vector

    async def chat(self, messages: list[dict], model: str | None = None) -> str:
        selected = model or self.chat_model
        installed = {m.get("name") for m in await self.list_models()}
        if selected not in installed:
            raise ValueError("Requested model is not installed in the local Ollama registry")
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.base_url}/api/chat",
                json={
                    "model": selected,
                    "stream": False,
                    "messages": messages,
                    "options": {"temperature": 0.1},
                },
            )
            response.raise_for_status()
            return response.json().get("message", {}).get("content", "")


provider = OllamaProvider()
