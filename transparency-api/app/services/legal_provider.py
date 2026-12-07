"""Контракт правового провайдера.

Сейчас работает локальный корпус. Внешний сервис полных текстов подключается
реализацией этого протокола; базовый сценарий от него не зависит.
"""
from typing import Protocol

from app.core.config import settings
from app.services import legal


class LegalProvider(Protocol):
    id: str
    title: str

    def available(self) -> tuple[bool, str]: ...
    def search(self, query: str, top_k: int = 5) -> list[dict]: ...
    def article(self, article_id: str) -> dict | None: ...
    def acts(self) -> list[dict]: ...


class LocalCorpusProvider:
    id = "local-corpus"
    title = "Локальный корпус НПА"

    def available(self) -> tuple[bool, str]:
        acts = legal.acts_summary()
        return True, f"{sum(a['articles'] for a in acts)} статей из {len(acts)} актов"

    def search(self, query: str, top_k: int = 5) -> list[dict]:
        return legal.search_articles(query, top_k=top_k)

    def article(self, article_id: str) -> dict | None:
        return legal.article_by_id(article_id)

    def acts(self) -> list[dict]:
        return legal.acts_summary()


class UnavailableProvider:
    """Заглушка для внешнего провайдера, который ещё не подключён."""

    def __init__(self, provider_id: str) -> None:
        self.id = provider_id
        self.title = f"Внешний провайдер ({provider_id})"

    def available(self) -> tuple[bool, str]:
        return False, "Провайдер не подключён; используется локальный корпус"

    def search(self, query: str, top_k: int = 5) -> list[dict]:
        return []

    def article(self, article_id: str) -> dict | None:
        return None

    def acts(self) -> list[dict]:
        return []


def get_legal_provider() -> LegalProvider:
    if settings.legal_provider == "local-corpus":
        return LocalCorpusProvider()
    return UnavailableProvider(settings.legal_provider)
