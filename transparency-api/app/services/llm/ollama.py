"""Локальная модель через Ollama. Данные не покидают машину."""
import httpx

from app.core.config import settings
from app.services.llm.base import LLMProvider


class OllamaProvider(LLMProvider):
    id = "ollama"
    title = "Локальная модель (Ollama)"
    requires_network = False

    def available(self) -> tuple[bool, str]:
        return True, f"Локальный сервис {settings.ollama_url}, модель {settings.ollama_model}"

    async def narrate(self, prompt: str, fallback: str) -> str:
        try:
            async with httpx.AsyncClient(timeout=120) as http:
                resp = await http.post(
                    f"{settings.ollama_url}/api/generate",
                    json={"model": settings.ollama_model, "prompt": prompt, "stream": False},
                )
                resp.raise_for_status()
                text = resp.json().get("response", "").strip()
                return text or fallback
        except Exception:
            return fallback
