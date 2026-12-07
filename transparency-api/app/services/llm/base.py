"""Контракт провайдера озвучивания."""
from typing import Protocol


class LLMProvider(Protocol):
    id: str
    title: str
    requires_network: bool

    def available(self) -> tuple[bool, str]:
        """(доступен, пояснение для интерфейса)."""
        ...

    async def narrate(self, prompt: str, fallback: str) -> str:
        """Сформулировать текст; при ошибке вернуть fallback."""
        ...
