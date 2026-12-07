"""Контракт извлечения фактов из документов.

Внешний OCR/NER не подключён. Новый экстрактор реализует этот протокол
и выбирается через APP_DOC_EXTRACTOR.
"""
from typing import Protocol


class DocumentExtractor(Protocol):
    id: str
    title: str
    requires_network: bool

    def available(self) -> tuple[bool, str]: ...

    async def extract(self, content: bytes, mime: str) -> list[dict]: ...
