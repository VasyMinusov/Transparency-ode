"""Провайдеры правового слоя.

Локальный корпус (конспекты статей, TF-IDF) — всегда активен.
Внешний провайдер подключается только при заданном APP_LEGAL_API_URL
(прокси/внутренний сервис с полными текстами). Официальные тексты в контур
не входят; интерфейс честно показывает, что работает локальный корпус.
"""
from app.core.config import settings
from app.services.legal import acts_summary


def providers() -> list[dict]:
    external_url = getattr(settings, "legal_api_url", "")
    acts = acts_summary()
    articles = sum(a["articles"] for a in acts)
    return [
        {"id": "local-corpus", "title": "Локальный корпус НПА",
         "status": "active" if settings.legal_provider == "local-corpus" else "available",
         "detail": (f"{articles} конспектов статей из {len(acts)} актов, "
                    "поиск TF-IDF (детерминированно)")},
        {"id": "external-pravo", "title": "Внешний источник правовых актов",
         "status": "configured" if external_url else "not-configured",
         "detail": ("Подключён через APP_LEGAL_API_URL" if external_url
                    else "Задайте APP_LEGAL_API_URL (прокси с полными текстами) — "
                         "до тех пор работает локальный корпус")},
    ]
