import httpx
from app.core.config import settings

class LocalAI:
    async def generate(self, prompt: str, system: str = "You are a cautious financial-institution assistant. Do not invent facts."):
        payload = {"model": settings.ollama_model, "stream": False,
                   "messages":[{"role":"system","content":system},{"role":"user","content":prompt}],
                   "options":{"temperature":0.2}}
        try:
            async with httpx.AsyncClient(timeout=90) as client:
                response = await client.post(f"{settings.ollama_url}/api/chat", json=payload)
                response.raise_for_status()
                return response.json().get("message",{}).get("content","")
        except Exception:
            return "Local AI model is unavailable. Check Ollama health, model availability, and network configuration."

ai = LocalAI()
