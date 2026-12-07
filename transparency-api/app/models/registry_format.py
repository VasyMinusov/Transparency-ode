"""Пользовательские форматы реестров.

Встроенные форматы описаны в коде (`app/services/registry_catalog.py`).
Технический раздел «Реестры» позволяет добавить собственный формат через
JSON-схему: поля, типы, обязательность и примеры. Схема хранится здесь.
"""
from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.entity import Base


class RegistryFormat(Base):
    __tablename__ = "registry_formats"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    title: Mapped[str] = mapped_column(String)
    description: Mapped[str] = mapped_column(String, default="")
    target: Mapped[str] = mapped_column(String, index=True)
    capabilities: Mapped[list] = mapped_column(JSON, default=list)
    fields: Mapped[list] = mapped_column(JSON, default=list)
    sample: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )
