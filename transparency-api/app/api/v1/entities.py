"""Эндпоинты работы с сущностями и связями."""
from fastapi import APIRouter, Depends, Header, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.procurement import ProcurementAdapter
from app.core.db import get_session
from app.models.entity import Entity, Relation
from app.schemas.entity import EntityOut, LoadResult, RelationOut
from app.services.audit import actor_name, record
from app.services.seed import seed_from_adapter

router = APIRouter(prefix="/api/v1", tags=["entities"])


@router.get("/entities", response_model=list[EntityOut])
async def list_entities(
    response: Response,
    entity_type: str | None = None,
    q: str | None = None,
    limit: int = 200,
    offset: int = 0,
    session: AsyncSession = Depends(get_session),
):
    stmt = select(Entity)
    if entity_type:
        stmt = stmt.where(Entity.entity_type == entity_type)
    if q and q.strip():
        # SQLite LIKE/lower не работают с кириллицей без ICU. Для локального
        # контура фильтруем в Python: данных немного, регистр учитывается честно.
        needle = q.strip().lower()
        rows = (await session.execute(stmt.order_by(Entity.name))).scalars().all()
        rows = [
            e for e in rows
            if needle in e.name.lower()
            or needle in (e.external_id or "").lower()
        ]
        response.headers["X-Total-Count"] = str(len(rows))
        return rows[offset:offset + min(limit, 1000)]
    total = (
        await session.execute(select(func.count()).select_from(stmt.subquery()))
    ).scalar_one()
    response.headers["X-Total-Count"] = str(total)
    stmt = stmt.order_by(Entity.name).limit(min(limit, 1000)).offset(offset)
    return (await session.execute(stmt)).scalars().all()


@router.get("/entities/{entity_id}", response_model=EntityOut)
async def get_entity(entity_id: int, session: AsyncSession = Depends(get_session)):
    stmt = select(Entity).where(Entity.id == entity_id)
    result = (await session.execute(stmt)).scalar_one_or_none()
    if result is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Entity not found")
    return result


@router.get("/entities/{entity_id}/relations", response_model=list[RelationOut])
async def entity_relations(entity_id: int, session: AsyncSession = Depends(get_session)):
    stmt = select(Relation).where(
        (Relation.source_id == entity_id) | (Relation.target_id == entity_id)
    )
    return (await session.execute(stmt)).scalars().all()


@router.post("/load", response_model=LoadResult)
async def load_data(
    session: AsyncSession = Depends(get_session),
    x_actor: str | None = Header(default=None, alias="X-Actor"),
):
    """Загрузка данных из адаптеров. Явно инициируется — детерминированный момент загрузки."""
    stats = await seed_from_adapter(session, ProcurementAdapter())
    from app.services import expert as _expert
    from app.services.datacache import bump
    _expert._verdict_cache.clear()
    _expert._signals_cache.clear()
    bump()  # граф и центральности пересчитаются при следующем запросе
    record(
        session,
        actor=actor_name(x_actor),
        action="data.load",
        object_type="source",
        object_id=ProcurementAdapter.source_name,
        payload=stats,
    )
    await session.commit()
    return LoadResult(source=ProcurementAdapter.source_name, **stats)
