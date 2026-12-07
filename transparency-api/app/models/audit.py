"""Аудит действий: кто и что изменил в контуре.

Журнал append-only: записи добавляются в тех же транзакциях, что и изменения.
Удаление через API не предусмотрено.
"""
from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.entity import Base


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    actor: Mapped[str] = mapped_column(String, default="", index=True)
    action: Mapped[str] = mapped_column(String, index=True)
    object_type: Mapped[str] = mapped_column(String, default="")
    object_id: Mapped[str] = mapped_column(String, default="")
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), index=True
    )
