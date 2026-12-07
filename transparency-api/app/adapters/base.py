"""Базовый интерфейс адаптера реестра.

Каждый источник (закупки, кадры, декларации) подключается через адаптер с единым
контрактом. Новый внешний реестр реализует этот интерфейс и регистрируется в
registry.py; ядро и API при этом не меняются.
"""
from abc import ABC, abstractmethod
from typing import ClassVar


class BaseAdapter(ABC):
    source_id: str = "base"
    title: str = "Базовый источник"
    capabilities: ClassVar[set[str]] = set()

    # Обратная совместимость с существующим кодом.
    source_name: str = "base"

    def available(self) -> tuple[bool, str]:
        """Доступен ли источник. Внешние адаптеры проверяют здесь сеть/файл."""
        return True, "Локальный источник"

    @abstractmethod
    def load(self) -> list[dict]:
        """Возвращает нормализованные связи:

        {
            "source": {"name": ..., "type": "org", "external_id": ..., "attributes": {...}},
            "target": {"name": ..., "type": "org", "external_id": ..., "attributes": {...}},
            "relation_type": "заключен_контракт",
            "weight": 1.0,
            "attributes": {...},   # детали связи; всегда содержит data_source
        }
        """
        ...
