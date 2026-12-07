"""Документы: загрузка, локальное извлечение фактов, очередь проверки человеком."""
from pathlib import Path

from fastapi import APIRouter, Depends, File, Header, HTTPException, Response, UploadFile
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.db import get_session
from app.models.document import Document
from app.schemas.document import DocumentOut, DocumentReviewIn
from app.services.audit import actor_name, record
from app.services.documents.local import (
    LocalExtractor,
    UnsupportedDocument,
    extract_facts,
    extract_text,
)
from app.services.documents.review import confirm_facts, file_sha256

router = APIRouter(prefix="/api/v1", tags=["documents"])

MAX_BYTES = 10 * 1024 * 1024
_MIME_BY_SUFFIX = {
    ".txt": "text/plain",
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


def _extractor():
    if settings.doc_extractor != "local":
        raise HTTPException(
            status_code=503,
            detail=f"Экстрактор «{settings.doc_extractor}» не подключён; доступен local",
        )
    return LocalExtractor()


@router.get("/documents/extractors")
async def extractors_status():
    extractor = LocalExtractor()
    ok, detail = extractor.available()
    return {"extractors": [{
        "id": extractor.id,
        "title": extractor.title,
        "requires_network": extractor.requires_network,
        "available": ok,
        "detail": detail,
        "enabled": settings.doc_extractor == extractor.id,
    }]}


@router.post("/documents", response_model=DocumentOut, status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_session),
    x_actor: str | None = Header(default=None, alias="X-Actor"),
):
    content = await file.read()
    if not content:
        raise HTTPException(status_code=422, detail="пустой файл")
    if len(content) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="файл больше 10 МБ")

    suffix = Path(file.filename or "").suffix.lower()
    mime = (file.content_type or "").lower()
    if not mime or mime == "application/octet-stream":
        mime = _MIME_BY_SUFFIX.get(suffix, "")
    if suffix not in _MIME_BY_SUFFIX or mime not in set(_MIME_BY_SUFFIX.values()):
        raise HTTPException(status_code=415, detail="поддерживаются TXT, DOCX и PDF")

    sha = file_sha256(content)
    existing = (
        await session.execute(select(Document).where(Document.sha256 == sha))
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=409,
                            detail=f"документ уже загружен: id={existing.id}")

    extractor = _extractor()
    ok, detail = extractor.available()
    if not ok:
        raise HTTPException(status_code=503, detail=detail)
    try:
        text = extract_text(content, mime)
        facts = extract_facts(text)
    except UnsupportedDocument as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    document = Document(
        filename=file.filename or f"document{suffix}",
        mime=mime,
        size=len(content),
        sha256=sha,
        status="pending",
        facts=facts,
        entity_ids=[],
        text_excerpt=text[:4000],
        error=None,
    )
    session.add(document)
    await session.flush()
    record(
        session,
        actor=actor_name(x_actor),
        action="document.upload",
        object_type="document",
        object_id=document.id,
        payload={"filename": document.filename, "sha256": sha, "facts": len(facts)},
    )
    await session.commit()
    await session.refresh(document)
    return document


@router.get("/documents", response_model=list[DocumentOut])
async def list_documents(
    response: Response,
    status: str | None = None,
    limit: int = 200,
    offset: int = 0,
    session: AsyncSession = Depends(get_session),
):
    stmt = select(Document)
    if status:
        stmt = stmt.where(Document.status == status)
    total = (
        await session.execute(select(func.count()).select_from(stmt.subquery()))
    ).scalar_one()
    response.headers["X-Total-Count"] = str(total)
    stmt = stmt.order_by(Document.uploaded_at.desc()).limit(min(limit, 1000)).offset(offset)
    return (await session.execute(stmt)).scalars().all()


@router.get("/documents/{document_id}", response_model=DocumentOut)
async def get_document(document_id: int, session: AsyncSession = Depends(get_session)):
    document = (
        await session.execute(select(Document).where(Document.id == document_id))
    ).scalar_one_or_none()
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return document


@router.post("/documents/{document_id}/review", response_model=DocumentOut)
async def review_document(
    document_id: int,
    payload: DocumentReviewIn,
    session: AsyncSession = Depends(get_session),
    x_actor: str | None = Header(default=None, alias="X-Actor"),
):
    document = (
        await session.execute(select(Document).where(Document.id == document_id))
    ).scalar_one_or_none()
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    if document.status != "pending":
        raise HTTPException(status_code=409,
                            detail=f"документ уже проверен: {document.status}")

    actor = actor_name(x_actor)
    if payload.status == "approved":
        entity_ids = await confirm_facts(
            session, document, payload.accepted_indexes, actor
        )
    else:
        document.status = "rejected"
        document.entity_ids = []
        entity_ids = []
    document.reviewer = actor
    document.note = payload.note or None
    record(
        session,
        actor=actor,
        action=f"document.{payload.status}",
        object_type="document",
        object_id=document.id,
        payload={"entities": entity_ids, "note": payload.note},
    )
    await session.commit()
    await session.refresh(document)
    return document
