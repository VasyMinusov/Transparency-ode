"""Схемы документов: загрузка, извлечённые факты, проверка человеком."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class DocumentFact(BaseModel):
    type: str
    value: str
    source: str = "local"


class DocumentOut(BaseModel):
    id: int
    filename: str
    mime: str
    size: int
    sha256: str
    status: str
    facts: list[DocumentFact]
    entity_ids: list[int]
    text_excerpt: str
    reviewer: str | None
    note: str | None
    uploaded_at: datetime
    reviewed_at: datetime | None


class DocumentReviewIn(BaseModel):
    status: Literal["approved", "rejected"]
    note: str = Field(default="", max_length=1000)
    # Индексы подтверждённых фактов. Пусто — все факты документа.
    accepted_indexes: list[int] | None = None
