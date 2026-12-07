"""Локальное извлечение фактов из документов."""
from app.services.documents.extractor import DocumentExtractor
from app.services.documents.local import LocalExtractor

__all__ = ["DocumentExtractor", "LocalExtractor"]
