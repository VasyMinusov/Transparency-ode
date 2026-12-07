"""Провайдеры озвучивания: offline и локальная Ollama.

Внешние облачные модели не подключены. Для нового провайдера достаточно
реализовать LLMProvider и зарегистрировать его в registry.py.
"""
from app.services.llm.registry import get_provider, narrate, providers_status

__all__ = ["get_provider", "narrate", "providers_status"]
