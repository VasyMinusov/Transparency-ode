"""Детерминированный провайдер: без сети и без модели."""
from app.services.llm.base import LLMProvider


class OfflineProvider(LLMProvider):
    id = "offline"
    title = "Детерминированный режим"
    requires_network = False

    def available(self) -> tuple[bool, str]:
        return True, "Работает без внешних сервисов"

    async def narrate(self, prompt: str, fallback: str) -> str:
        return fallback
