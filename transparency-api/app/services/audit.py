"""Запись событий аудита."""
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AuditEvent


def actor_name(value: str | None) -> str:
    """Имя автора из заголовка X-Actor. Пусто — анонимный локальный пользователь."""
    name = (value or "").strip()
    return name[:120] or "local"


def record(
    session: AsyncSession,
    *,
    actor: str,
    action: str,
    object_type: str = "",
    object_id: str | int = "",
    payload: dict | None = None,
) -> AuditEvent:
    """Добавляет событие в текущую транзакцию. Коммит — на вызывающем коде."""
    event = AuditEvent(
        actor=actor_name(actor),
        action=action,
        object_type=object_type,
        object_id=str(object_id),
        payload=payload or {},
    )
    session.add(event)
    return event
