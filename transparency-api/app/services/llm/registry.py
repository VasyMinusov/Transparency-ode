"""Реестр провайдеров озвучивания.

GigaChat и другие облачные сервисы намеренно не зарегистрированы.
Точка входа для нового провайдера: реализовать LLMProvider и добавить его в _PROVIDERS.
"""
from app.core.config import settings
from app.services.llm.base import LLMProvider
from app.services.llm.offline import OfflineProvider
from app.services.llm.ollama import OllamaProvider

_PROVIDERS: dict[str, LLMProvider] = {
    OfflineProvider.id: OfflineProvider(),
    OllamaProvider.id: OllamaProvider(),
}


def get_provider(provider_id: str | None = None) -> LLMProvider:
    return _PROVIDERS.get(provider_id or settings.llm_provider, _PROVIDERS["offline"])


def providers_status() -> list[dict]:
    out = []
    for provider in _PROVIDERS.values():
        ok, detail = provider.available()
        out.append({
            "id": provider.id,
            "title": provider.title,
            "requires_network": provider.requires_network,
            "available": ok,
            "detail": detail,
        })
    return out


async def narrate(prompt: str, fallback: str) -> str:
    """Озвучить через активный провайдер; при ошибке — детерминированный fallback."""
    provider = get_provider()
    if not provider.available()[0]:
        return fallback
    try:
        return await provider.narrate(prompt, fallback)
    except Exception:
        return fallback
