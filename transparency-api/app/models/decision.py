"""Решения сотрудника по сигналам: человек подтверждает или отклоняет гипотезу."""
from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.entity import Base


class Decision(Base):
    """Текущее состояние решения по конкретному сигналу.

    `decision` сохранён для обратной совместимости: confirmed | rejected.
    `status` расширяет его стадиями new | in_review | confirmed | rejected.
    `signal_key` привязывает решение к конкретному сигналу, а не только к сущности.
    """
    __tablename__ = "decisions"

    id: Mapped[int] = mapped_column(primary_key=True)
    entity_id: Mapped[int] = mapped_column(ForeignKey("entities.id"), index=True)
    signal_key: Mapped[str] = mapped_column(String, default="", index=True)
    rule: Mapped[str] = mapped_column(String, default="", index=True)
    author: Mapped[str] = mapped_column(String, default="")
    decision: Mapped[str] = mapped_column(String)  # confirmed | rejected
    status: Mapped[str] = mapped_column(String, default="new", index=True)
    comment: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )
