"""Проверка документов человеком: подтверждённые факты → сущности графа."""
import hashlib
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document
from app.models.entity import Entity


def file_sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


async def _find_or_create(
    session: AsyncSession,
    *,
    name: str,
    entity_type: str,
    external_id: str | None,
    attributes: dict,
) -> Entity:
    stmt = select(Entity).where(Entity.name == name, Entity.entity_type == entity_type)
    if external_id:
        stmt = select(Entity).where(Entity.external_id == external_id,
                                   Entity.entity_type == entity_type)
    entity = (await session.execute(stmt)).scalars().first()
    if entity is not None:
        return entity
    entity = Entity(name=name, entity_type=entity_type,
                    external_id=external_id, attributes=attributes)
    session.add(entity)
    await session.flush()
    return entity


async def confirm_facts(
    session: AsyncSession,
    document: Document,
    accepted_indexes: list[int] | None,
    actor: str,
) -> list[int]:
    """Создать сущности только из подтверждённых фактов. Без связей и выводов."""
    facts = document.facts or []
    if accepted_indexes is None:
        indexes = range(len(facts))
    else:
        indexes = [i for i in accepted_indexes if 0 <= i < len(facts)]

    selected = [facts[i] for i in indexes]
    inns = [f["value"] for f in selected if f["type"] == "inn"]
    orgs = [f for f in selected if f["type"] == "organization"]
    persons = [f for f in selected if f["type"] == "person"]
    # ИНН привязываем, только если он однозначен: одна организация и один ИНН.
    org_inn = inns[0] if len(inns) == 1 and len(orgs) == 1 else None

    provenance = {
        "data_source": "document_upload",
        "document_id": document.id,
        "document_sha256": document.sha256,
        "document_filename": document.filename,
        "confirmed_by": actor,
        "synthetic": True,
    }
    created: list[int] = []
    for org in orgs:
        entity = await _find_or_create(
            session,
            name=org["value"],
            entity_type="org",
            external_id=org_inn,
            attributes={**provenance, "extracted_from": "organization"},
        )
        created.append(entity.id)
    for person in persons:
        entity = await _find_or_create(
            session,
            name=person["value"],
            entity_type="person",
            external_id=None,
            attributes={**provenance, "extracted_from": "person"},
        )
        created.append(entity.id)
    if not created and inns:
        for inn in inns:
            entity = await _find_or_create(
                session,
                name=f"Организация ИНН {inn}",
                entity_type="org",
                external_id=inn,
                attributes={**provenance, "extracted_from": "inn"},
            )
            created.append(entity.id)

    document.status = "approved"
    document.entity_ids = sorted(set(created))
    document.reviewed_at = datetime.now(UTC)
    return document.entity_ids
