"""Метаданные контура: версии, объёмы данных, провайдеры и источники."""
from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.registry import sources_status
from app.core.config import settings
from app.core.db import get_session
from app.core.version import APP_VERSION
from app.models.entity import Entity, Relation
from app.models.tender import Bid, Tender
from app.services.datacache import version as data_version
from app.services.legal import acts_summary
from app.services.llm import providers_status
from app.services.predictor import model_card

router = APIRouter(prefix="/api/v1", tags=["meta"])


@router.get("/meta")
async def meta(session: AsyncSession = Depends(get_session)):
    counts = {
        "entities": (await session.execute(select(func.count(Entity.id)))).scalar_one(),
        "relations": (await session.execute(select(func.count(Relation.id)))).scalar_one(),
        "tenders": (await session.execute(select(func.count(Tender.id)))).scalar_one(),
        "bids": (await session.execute(select(func.count(Bid.id)))).scalar_one(),
    }
    acts = acts_summary()
    return {
        "app_version": APP_VERSION,
        "dataset": "synthetic" if "procurement_mock" in settings.enabled_source_ids else "mixed",
        "data_version": data_version(),
        "counts": counts,
        "sources": sources_status(),
        "model": model_card(),
        "legal_corpus": {"articles": sum(a["articles"] for a in acts), "acts": len(acts)},
        "providers": {
            "llm": providers_status(),
            "legal": settings.legal_provider,
            "documents": settings.doc_extractor,
        },
    }
