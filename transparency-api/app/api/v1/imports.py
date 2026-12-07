"""Реестры: техническое управление форматами и импорт выгрузок.

Раздел рассчитан на специалиста по данным:
* каталог встроенных и пользовательских форматов;
* JSON-схема формата: создание, проверка, изменение и удаление;
* предпросмотр и импорт CSV/JSON-файла;
* предпросмотр и импорт JSON-массива без файла;
* история загрузок и удаление записи администратором.
"""
from __future__ import annotations

import csv
import io
import json
from typing import Any

from fastapi import (
    APIRouter,
    Body,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    Response,
    UploadFile,
)
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.models.import_batch import ImportBatch
from app.services.audit import actor_name, record
from app.services.datacache import bump
from app.services.registry_catalog import FormatSpec
from app.services.registry_formats import (
    FormatValidationError,
    catalog,
    create_custom_format,
    delete_custom_format,
    get_custom_format,
    resolve_format,
    update_custom_format,
)
from app.services.registry_import import (
    ImportFileError,
    ParsedImport,
    apply_import,
    build_parsed,
)

router = APIRouter(prefix="/api/v1", tags=["imports"])

MAX_UPLOAD = 10 * 1024 * 1024


class JsonImportRequest(BaseModel):
    """JSON-массив для обработки без файла. `rows` и `data` — синонимы."""

    format_id: str = Field(min_length=1, max_length=64)
    rows: list[dict[str, Any]] | None = None
    data: list[dict[str, Any]] | None = None
    mapping: dict[str, str | None] | None = None
    filename: str = Field(default="inline.json", max_length=200)


def _mapping(raw: str | None) -> dict[str, str | None] | None:
    if not raw:
        return None
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=422, detail="mapping должен быть JSON-объектом") from exc
    if not isinstance(value, dict):
        raise HTTPException(status_code=422, detail="mapping должен быть JSON-объектом")
    return {
        str(key): (str(item).strip() or None) if item not in (None, "") else None
        for key, item in value.items()
    }


async def _read_upload(file: UploadFile) -> bytes:
    content = await file.read()
    if not content:
        raise HTTPException(status_code=422, detail="пустой файл")
    if len(content) > MAX_UPLOAD:
        raise HTTPException(status_code=413, detail="файл больше 10 МБ")
    return content


async def _spec(session: AsyncSession, format_id: str) -> FormatSpec:
    spec = await resolve_format(session, format_id)
    if spec is None:
        raise HTTPException(
            status_code=404,
            detail=f"формат «{format_id}» не найден",
        )
    return spec


def _parsed_payload(parsed: ParsedImport, *, format_id: str, source: str,
                    filename: str) -> dict[str, Any]:
    return {
        "format_id": format_id,
        "filename": filename,
        "source": source,
        "file_format": parsed.file_format,
        "columns": parsed.columns,
        "mapping": parsed.mapping,
        "missing_required": parsed.missing_required,
        "ignored_columns": parsed.ignored_columns,
        "row_count": len(parsed.rows),
        "valid_rows": len(parsed.valid_rows),
        "invalid_rows": parsed.invalid_rows,
        "can_import": not parsed.missing_required and bool(parsed.valid_rows),
        "preview": parsed.preview(),
        "issues": parsed.issues,
    }


def _format_payload(spec: FormatSpec) -> dict[str, Any]:
    payload = spec.as_dict()
    payload.update({"builtin": False, "origin": "custom"})
    return payload


async def _commit(
    session: AsyncSession,
    spec: FormatSpec,
    parsed: ParsedImport,
    filename: str,
    x_actor: str | None,
) -> dict[str, Any]:
    if parsed.missing_required:
        raise HTTPException(
            status_code=422,
            detail="не сопоставлены обязательные поля: " + ", ".join(parsed.missing_required),
        )
    if not parsed.valid_rows:
        raise HTTPException(status_code=422, detail="в файле нет корректных строк")

    stats = await apply_import(session, spec, parsed.valid_rows, filename)
    issues = parsed.issues + list(stats.get("issues", []))
    rows_skipped = len(parsed.rows) - int(stats["rows_imported"])
    batch = ImportBatch(
        format_id=spec.id,
        filename=filename,
        source=f"import:{filename}",
        status="partial" if rows_skipped else "completed",
        rows_total=len(parsed.rows),
        rows_imported=int(stats["rows_imported"]),
        rows_skipped=max(rows_skipped, 0),
        entities_created=int(stats["entities_created"]),
        relations_created=int(stats["relations_created"]),
        issues=issues[:100],
        actor=actor_name(x_actor),
    )
    session.add(batch)
    await session.flush()
    record(
        session,
        actor=batch.actor,
        action="registry.import",
        object_type="import_batch",
        object_id=batch.id,
        payload={"format": spec.id, "filename": batch.filename,
                 "rows_imported": batch.rows_imported, "rows_skipped": rows_skipped},
    )
    await session.commit()
    await session.refresh(batch)

    # Импорт меняет граф и сигналы: сбрасываем кэши и поднимаем версию данных.
    from app.services import expert as _expert
    _expert._verdict_cache.clear()
    _expert._signals_cache.clear()
    bump()

    return {
        "id": batch.id,
        "format_id": batch.format_id,
        "filename": batch.filename,
        "status": batch.status,
        "rows_total": batch.rows_total,
        "rows_imported": batch.rows_imported,
        "rows_skipped": batch.rows_skipped,
        "entities_created": batch.entities_created,
        "relations_created": batch.relations_created,
        "issues": batch.issues,
        "created_at": batch.created_at,
    }


def _json_rows(request: JsonImportRequest) -> list[dict[str, Any]]:
    rows = request.rows if request.rows is not None else request.data
    if rows is None:
        raise HTTPException(status_code=422, detail="передайте rows или data — массив объектов")
    if not isinstance(rows, list):
        raise HTTPException(status_code=422, detail="rows должен быть массивом объектов")
    return rows


# ── Каталог и JSON-схемы ────────────────────────────────────────────────────

@router.get("/imports/formats")
async def import_formats(session: AsyncSession = Depends(get_session)):
    """Каталог: встроенные и пользовательские форматы."""
    return {"formats": await catalog(session)}


@router.post("/imports/formats/validate")
async def validate_format(payload: dict[str, Any] = Body(...)):
    """Проверить JSON-схему без сохранения."""
    from app.services.registry_formats import parse_format_payload

    try:
        spec = parse_format_payload(payload, allow_builtin_id=True)
    except FormatValidationError as exc:
        return {"valid": False, "errors": exc.errors, "format": None}
    return {"valid": True, "errors": [], "format": spec.as_dict()}


@router.post("/imports/formats", status_code=201)
async def create_format(
    payload: dict[str, Any] = Body(...),
    session: AsyncSession = Depends(get_session),
    x_actor: str | None = Header(default=None, alias="X-Actor"),
):
    """Создать пользовательский формат из JSON-схемы."""
    try:
        spec = await create_custom_format(session, payload)
    except FormatValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors) from exc
    record(
        session,
        actor=actor_name(x_actor),
        action="registry.format.create",
        object_type="registry_format",
        object_id=spec.id,
        payload={"title": spec.title, "target": spec.target,
                 "fields": len(spec.fields)},
    )
    await session.commit()
    return _format_payload(spec)


@router.put("/imports/formats/{format_id}")
async def update_format(
    format_id: str,
    payload: dict[str, Any] = Body(...),
    session: AsyncSession = Depends(get_session),
    x_actor: str | None = Header(default=None, alias="X-Actor"),
):
    """Изменить пользовательский формат. Встроенные форматы неизменяемы."""
    if await get_custom_format(session, format_id) is None:
        raise HTTPException(status_code=404, detail=f"формат «{format_id}» не найден")
    try:
        spec = await update_custom_format(session, format_id, payload)
    except FormatValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors) from exc
    record(
        session,
        actor=actor_name(x_actor),
        action="registry.format.update",
        object_type="registry_format",
        object_id=spec.id,
        payload={"title": spec.title, "target": spec.target,
                 "fields": len(spec.fields)},
    )
    await session.commit()
    return _format_payload(spec)


@router.delete("/imports/formats/{format_id}", status_code=204)
async def delete_format(
    format_id: str,
    session: AsyncSession = Depends(get_session),
    x_actor: str | None = Header(default=None, alias="X-Actor"),
):
    """Удалить пользовательский формат. Встроенные форматы защищены."""
    if await get_custom_format(session, format_id) is None:
        raise HTTPException(status_code=404, detail=f"формат «{format_id}» не найден")
    await delete_custom_format(session, format_id)
    record(
        session,
        actor=actor_name(x_actor),
        action="registry.format.delete",
        object_type="registry_format",
        object_id=format_id,
        payload={},
    )
    await session.commit()
    return Response(status_code=204)


@router.get("/imports/formats/{format_id}/template")
async def import_template(
    format_id: str,
    fmt: str = "csv",
    session: AsyncSession = Depends(get_session),
):
    """Скачать шаблон выгрузки. fmt: csv | json."""
    spec = await _spec(session, format_id)
    rows = spec.sample_rows
    headers = [item.key for item in spec.fields]
    if fmt == "json":
        body = json.dumps(rows, ensure_ascii=False, indent=2)
        return Response(
            content=body.encode("utf-8"),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{spec.id}_template.json"'},
        )
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=headers, delimiter=";", lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({key: row.get(key, "") for key in headers})
    return Response(
        content=buffer.getvalue().encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{spec.id}_template.csv"'},
    )


# ── Файловый импорт ─────────────────────────────────────────────────────────

@router.post("/imports/preview")
async def import_preview(
    file: UploadFile = File(...),
    format_id: str = Form(...),
    mapping: str | None = Form(default=None),
    session: AsyncSession = Depends(get_session),
):
    """Разобрать файл и показать сопоставление, строки и ошибки без записи в БД."""
    spec = await _spec(session, format_id)
    content = await _read_upload(file)
    try:
        parsed = build_parsed(content, file.filename or "upload", spec, _mapping(mapping))
    except ImportFileError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _parsed_payload(
        parsed, format_id=spec.id, source="file", filename=file.filename or "upload",
    )


@router.post("/imports/commit")
async def import_commit(
    file: UploadFile = File(...),
    format_id: str = Form(...),
    mapping: str | None = Form(default=None),
    session: AsyncSession = Depends(get_session),
    x_actor: str | None = Header(default=None, alias="X-Actor"),
):
    """Загрузить файл в БД. Корректные строки импортируются, ошибки возвращаются."""
    spec = await _spec(session, format_id)
    content = await _read_upload(file)
    try:
        parsed = build_parsed(content, file.filename or "upload", spec, _mapping(mapping))
    except ImportFileError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return await _commit(session, spec, parsed, file.filename or "upload", x_actor)


# ── JSON без файла ──────────────────────────────────────────────────────────

@router.post("/imports/json/preview")
async def json_preview(
    request: JsonImportRequest,
    session: AsyncSession = Depends(get_session),
):
    """Обработать JSON-массив без файла: сопоставление, проверка, предпросмотр."""
    spec = await _spec(session, request.format_id)
    rows = _json_rows(request)
    content = json.dumps(rows, ensure_ascii=False).encode("utf-8")
    try:
        parsed = build_parsed(content, request.filename, spec, request.mapping)
    except ImportFileError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _parsed_payload(
        parsed, format_id=spec.id, source="json", filename=request.filename,
    )


@router.post("/imports/json/commit")
async def json_commit(
    request: JsonImportRequest,
    session: AsyncSession = Depends(get_session),
    x_actor: str | None = Header(default=None, alias="X-Actor"),
):
    """Импортировать JSON-массив без файла."""
    spec = await _spec(session, request.format_id)
    rows = _json_rows(request)
    content = json.dumps(rows, ensure_ascii=False).encode("utf-8")
    try:
        parsed = build_parsed(content, request.filename, spec, request.mapping)
    except ImportFileError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return await _commit(session, spec, parsed, request.filename, x_actor)


# ── История ─────────────────────────────────────────────────────────────────

@router.get("/imports/history")
async def import_history(
    response: Response,
    format_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
    session: AsyncSession = Depends(get_session),
):
    stmt = select(ImportBatch)
    if format_id:
        stmt = stmt.where(ImportBatch.format_id == format_id)
    total = (await session.execute(
        select(func.count()).select_from(stmt.subquery())
    )).scalar_one()
    response.headers["X-Total-Count"] = str(total)
    stmt = stmt.order_by(ImportBatch.created_at.desc()).limit(min(limit, 200)).offset(offset)
    rows = (await session.execute(stmt)).scalars().all()
    return [
        {
            "id": row.id,
            "format_id": row.format_id,
            "filename": row.filename,
            "source": row.source,
            "status": row.status,
            "rows_total": row.rows_total,
            "rows_imported": row.rows_imported,
            "rows_skipped": row.rows_skipped,
            "entities_created": row.entities_created,
            "relations_created": row.relations_created,
            "issues": row.issues,
            "actor": row.actor,
            "created_at": row.created_at,
        }
        for row in rows
    ]


@router.delete("/imports/history/{batch_id}")
async def delete_history(
    batch_id: int,
    session: AsyncSession = Depends(get_session),
    x_actor: str | None = Header(default=None, alias="X-Actor"),
):
    """Удалить запись истории. Данные, созданные импортом, не откатываются."""
    row = await session.get(ImportBatch, batch_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"запись «{batch_id}» не найдена")
    await session.delete(row)
    record(
        session,
        actor=actor_name(x_actor),
        action="registry.history.delete",
        object_type="import_batch",
        object_id=batch_id,
        payload={"format": row.format_id, "filename": row.filename},
    )
    await session.commit()
    return {"deleted": batch_id}
