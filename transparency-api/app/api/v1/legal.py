"""Эндпоинты правового слоя: поиск по корпусу НПА на уровне статей."""
from fastapi import APIRouter, HTTPException, Query

from app.services.legal import acts_summary, article_by_id, articles_by_act
from app.services.legal_provider import get_legal_provider
from app.services.legal_sources import providers

router = APIRouter(prefix="/api/v1", tags=["legal"])


@router.get("/legal/search")
async def legal_search(
    q: str = Query(min_length=2),
    act: str | None = None,
    top_k: int = 5,
):
    """Поиск релевантных статей по описанию нарушения (русский запрос)."""
    limit = min(top_k, 20)
    results = get_legal_provider().search(q, top_k=100 if act else limit)
    if act:
        results = [r for r in results if r["act"].lower() == act.lower()][:limit]
    return {"query": q, "act": act, "results": results}


@router.get("/legal/acts")
async def legal_acts():
    """Акты в корпусе, сгруппированные по статьям."""
    return {"acts": acts_summary(), "grouped": articles_by_act()}


@router.get("/legal/articles/{article_id}")
async def legal_article(article_id: str):
    entry = article_by_id(article_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Статья не найдена")
    return entry


@router.get("/legal/providers")
async def legal_providers():
    """Провайдеры правового слоя и их статус."""
    return {"providers": providers()}
