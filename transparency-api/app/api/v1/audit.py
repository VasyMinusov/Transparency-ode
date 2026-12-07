"""Чтение журнала аудита. Только чтение: записи неизменяемы."""
from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.models.audit import AuditEvent

router = APIRouter(prefix="/api/v1", tags=["audit"])


@router.get("/audit")
async def list_audit(
    response: Response,
    action: str | None = None,
    actor: str | None = None,
    object_type: str | None = None,
    limit: int = 200,
    offset: int = 0,
    session: AsyncSession = Depends(get_session),
):
    stmt = select(AuditEvent)
    if action:
        stmt = stmt.where(AuditEvent.action == action)
    if actor:
        stmt = stmt.where(AuditEvent.actor == actor)
    if object_type:
        stmt = stmt.where(AuditEvent.object_type == object_type)
    total = (
        await session.execute(select(func.count()).select_from(stmt.subquery()))
    ).scalar_one()
    response.headers["X-Total-Count"] = str(total)
    stmt = stmt.order_by(AuditEvent.created_at.desc()).limit(min(limit, 1000)).offset(offset)
    rows = (await session.execute(stmt)).scalars().all()
    return [
        {
            "id": row.id,
            "actor": row.actor,
            "action": row.action,
            "object_type": row.object_type,
            "object_id": row.object_id,
            "payload": row.payload,
            "created_at": row.created_at,
        }
        for row in rows
    ]
