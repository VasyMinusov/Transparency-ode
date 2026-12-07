"""Журнал решений сотрудника: решение привязано к конкретному сигналу."""
from fastapi import APIRouter, Depends, Header, HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.models.decision import Decision
from app.models.entity import Entity
from app.schemas.decision import DecisionIn, DecisionOut
from app.services.audit import actor_name, record

router = APIRouter(prefix="/api/v1", tags=["decisions"])

_STATUS_DECISION = {"confirmed": "confirmed", "rejected": "rejected"}


@router.post("/decisions", response_model=DecisionOut, status_code=201)
async def create_decision(
    payload: DecisionIn,
    session: AsyncSession = Depends(get_session),
    x_actor: str | None = Header(default=None, alias="X-Actor"),
):
    entity = (
        await session.execute(select(Entity).where(Entity.id == payload.entity_id))
    ).scalar_one_or_none()
    if entity is None:
        raise HTTPException(status_code=404, detail="Entity not found")

    status = payload.status or payload.decision or "new"
    legacy_decision = _STATUS_DECISION.get(status, "rejected")
    decision = Decision(
        entity_id=payload.entity_id,
        signal_key=payload.signal_key,
        rule=payload.rule,
        author=payload.author,
        status=status,
        decision=legacy_decision,
        comment=payload.comment,
    )
    session.add(decision)
    await session.flush()
    record(
        session,
        actor=actor_name(x_actor),
        action="decision.create",
        object_type="decision",
        object_id=decision.id,
        payload={
            "entity_id": payload.entity_id,
            "signal_key": payload.signal_key,
            "rule": payload.rule,
            "status": status,
        },
    )
    await session.commit()
    await session.refresh(decision)
    return decision


@router.get("/decisions", response_model=list[DecisionOut])
async def list_decisions(
    response: Response,
    entity_id: int | None = None,
    signal_key: str | None = None,
    status: str | None = None,
    author: str | None = None,
    limit: int = 200,
    offset: int = 0,
    session: AsyncSession = Depends(get_session),
):
    stmt = select(Decision)
    if entity_id is not None:
        stmt = stmt.where(Decision.entity_id == entity_id)
    if signal_key:
        stmt = stmt.where(Decision.signal_key == signal_key)
    if status:
        stmt = stmt.where(Decision.status == status)
    if author:
        stmt = stmt.where(Decision.author == author)
    total = (
        await session.execute(select(func.count()).select_from(stmt.subquery()))
    ).scalar_one()
    response.headers["X-Total-Count"] = str(total)
    stmt = stmt.order_by(Decision.created_at.desc()).limit(min(limit, 1000)).offset(offset)
    return (await session.execute(stmt)).scalars().all()
