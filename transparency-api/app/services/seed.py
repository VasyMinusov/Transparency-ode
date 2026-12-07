"""Загрузка данных адаптеров в БД. Идемпотентна: повторный вызов — no-op."""
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.base import BaseAdapter
from app.adapters.declarations import DeclarationsAdapter
from app.adapters.tenders import TendersAdapter
from app.models.declaration import Declaration
from app.models.entity import Entity, Relation
from app.models.tender import Bid, Tender


async def _get_or_create_entity(
    session: AsyncSession,
    name: str,
    entity_type: str,
    external_id: str | None,
    attributes: dict | None = None,
) -> Entity:
    stmt = select(Entity).where(
        Entity.entity_type == entity_type, Entity.external_id == external_id
    )
    entity = (await session.execute(stmt)).scalar_one_or_none()
    if entity is None:
        entity = Entity(
            name=name,
            entity_type=entity_type,
            external_id=external_id,
            attributes=attributes or {},
        )
        session.add(entity)
        await session.flush()
    elif attributes:
        merged = dict(entity.attributes or {})
        for k, v in attributes.items():
            if v is not None and k not in merged:
                merged[k] = v
        entity.attributes = merged  # дозаполняем недостающие атрибуты (адрес, ЕГРЮЛ-признаки)
    return entity


async def persist_relations(session: AsyncSession, rows: list[dict]) -> tuple[int, int]:
    """Создать сущности и связи из нормализованных записей адаптера.

    Сущности кэшируются по (тип, внешний ID): каждая связь больше не делает
    повторный SELECT для уже известной стороны.
    """
    cache: dict[tuple[str, str | None], Entity] = {}
    created_entities = 0
    created_relations = 0

    # Один SELECT на все внешние идентификаторы вместо запроса на каждую связь.
    external_ids = {
        side.get("external_id")
        for rel in rows for side in (rel["source"], rel["target"])
        if side.get("external_id")
    }
    if external_ids:
        existing_entities = (await session.execute(
            select(Entity).where(Entity.external_id.in_(external_ids))
        )).scalars().all()
        for item in existing_entities:
            cache[(item.entity_type, item.external_id)] = item

    async def entity(side: dict) -> Entity:
        nonlocal created_entities
        external_id = side.get("external_id")
        key = (side["type"], external_id or side["name"].strip().casefold())
        found = cache.get(key)
        if found is None:
            found = (await session.execute(
                select(Entity).where(
                    Entity.entity_type == side["type"],
                    Entity.external_id == external_id,
                ).limit(1)
            )).scalar_one_or_none()
            if found is None:
                found = Entity(
                    name=side["name"],
                    entity_type=side["type"],
                    external_id=external_id,
                    attributes=side.get("attributes") or {},
                )
                session.add(found)
                await session.flush()
                created_entities += 1
            elif side.get("attributes"):
                merged = dict(found.attributes or {})
                for name, value in side["attributes"].items():
                    if value is not None and name not in merged:
                        merged[name] = value
                found.attributes = merged
            cache[key] = found
        elif side.get("attributes"):
            merged = dict(found.attributes or {})
            for name, value in side["attributes"].items():
                if value is not None and name not in merged:
                    merged[name] = value
            found.attributes = merged
        return found

    for rel in rows:
        source = await entity(rel["source"])
        target = await entity(rel["target"])
        session.add(Relation(
            source_id=source.id,
            target_id=target.id,
            relation_type=rel["relation_type"],
            weight=rel["weight"],
            attributes=rel["attributes"],
        ))
        created_relations += 1
    return created_entities, created_relations


# Прежнее имя оставлено для совместимости внутренних вызовов.
_persist_relations = persist_relations


async def seed_from_adapter(session: AsyncSession, adapter: BaseAdapter) -> dict:
    # Защита от дублирования: если связи уже загружены — ничего не делаем.
    existing = (await session.execute(select(func.count(Relation.id)))).scalar_one()
    if existing:
        await session.commit()
        return {"entities_created": 0, "relations_created": 0}

    created_entities, created_relations = await _persist_relations(session, adapter.load())

    await session.commit()
    from app.services.datacache import bump
    bump()
    return {"entities_created": created_entities, "relations_created": created_relations}


async def seed_hr(session: AsyncSession, adapter: BaseAdapter) -> dict:
    """Загрузка кадрового мока. Отдельный guard: не смешивается с закупками."""
    hr_types = ("работает_в", "работал_в", "родственник")
    existing = (await session.execute(
        select(func.count(Relation.id)).where(Relation.relation_type.in_(hr_types))
    )).scalar_one()
    if existing:
        await session.commit()
        return {"entities_created": 0, "relations_created": 0}

    created_entities, created_relations = await _persist_relations(session, adapter.load())
    await session.commit()
    from app.services.datacache import bump
    bump()
    return {"entities_created": created_entities, "relations_created": created_relations}


async def seed_tenders(session: AsyncSession, adapter: TendersAdapter | None = None) -> dict:
    """Загрузка тендеров и заявок. Идемпотентна: повторный вызов — no-op."""
    from sqlalchemy import func as _func
    existing = (await session.execute(select(_func.count(Tender.id)))).scalar_one()
    if existing:
        await session.commit()
        return {"tenders_created": 0, "bids_created": 0}
    adapter = adapter or TendersAdapter()
    tender_rows = adapter.load_tenders()
    bid_rows = adapter.load_bids()

    async def _ent(inn: str, name: str, etype: str = "org") -> Entity:
        return await _get_or_create_entity(session, name, etype, inn)

    tenders_created = bids_created = 0
    for t in tender_rows:
        customer = await _ent(t["customer_inn"], t["customer_name"])
        session.add(Tender(
            external_id=str(t["id"]),
            customer_id=customer.id, subject=t["subject"], procedure=t["procedure"],
            date=t["date"], submission_days=t["submission_days"], start_price=t["start_price"],
            attributes={"data_source": adapter.source_name},
        ))
        tenders_created += 1
    await session.flush()

    tenders_db = (await session.execute(select(Tender).order_by(Tender.id))).scalars().all()
    id_map = {str(t_data["id"]): t_db.id for t_data, t_db in
              zip(tender_rows, tenders_db, strict=True)}
    for b in bid_rows:
        supplier = await _ent(b["supplier_inn"], b["supplier_name"])
        attributes = dict(b.get("attributes") or {})
        attributes["data_source"] = adapter.source_name
        session.add(Bid(tender_id=id_map[str(b["tender_id"])], supplier_id=supplier.id,
                        price=b["price"], is_winner=b["is_winner"],
                        attributes=attributes))
        bids_created += 1
    await session.commit()
    return {"tenders_created": tenders_created, "bids_created": bids_created}


async def seed_declarations(session: AsyncSession, adapter: DeclarationsAdapter) -> dict:
    """Загрузка синтетических деклараций. Идемпотентна; граф не меняется."""
    existing = (await session.execute(select(func.count(Declaration.id)))).scalar_one()
    if existing:
        await session.commit()
        return {"declarations_created": 0}

    rows = adapter.load_rows()
    for row in rows:
        session.add(Declaration(**row))
    await session.commit()
    return {"declarations_created": len(rows)}
