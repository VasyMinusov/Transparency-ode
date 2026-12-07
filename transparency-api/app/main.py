"""Точка входа FastAPI-приложения."""
import hashlib
import logging
import time
import uuid
from collections import deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, Response

from app.adapters.declarations import DeclarationsAdapter
from app.adapters.hr import HrAdapter
from app.adapters.procurement import ProcurementAdapter
from app.api.v1.agent import router as agent_router
from app.api.v1.audit import router as audit_router
from app.api.v1.auth import router as auth_router
from app.api.v1.decisions import router as decisions_router
from app.api.v1.declarations import router as declarations_router
from app.api.v1.documents import router as documents_router
from app.api.v1.entities import router as entities_router
from app.api.v1.expert import router as expert_router
from app.api.v1.graph import router as graph_router
from app.api.v1.imports import router as imports_router
from app.api.v1.legal import router as legal_router
from app.api.v1.meta import router as meta_router
from app.api.v1.report import router as report_router
from app.api.v1.risk import router as risk_router
from app.core.config import settings
from app.core.db import async_session, init_db
from app.core.security import has_role, request_role, required_role
from app.core.version import APP_VERSION
from app.models.audit import AuditEvent  # noqa: F401 — регистрация в metadata
from app.models.decision import Decision  # noqa: F401 — регистрация в metadata
from app.models.declaration import Declaration  # noqa: F401 — регистрация в metadata
from app.models.document import Document  # noqa: F401 — регистрация в metadata
from app.models.entity import Base
from app.models.import_batch import ImportBatch  # noqa: F401 — регистрация в metadata
from app.models.registry_format import RegistryFormat  # noqa: F401 — регистрация в metadata
from app.models.tender import Bid, Tender  # noqa: F401 — регистрация в metadata
from app.services.seed import (
    seed_declarations,
    seed_from_adapter,
    seed_hr,
    seed_tenders,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db(Base)
    # Первичное наполнение, если БД пустая (идемпотентно)
    async with async_session() as session:
        await seed_from_adapter(session, ProcurementAdapter())
        await seed_tenders(session)
        # Кадровый мок выключен по умолчанию: включается через APP_ENABLED_SOURCES.
        if HrAdapter.source_id in settings.enabled_source_ids:
            await seed_hr(session, HrAdapter())
        # Декларации — отдельная чувствительная база; выключены по умолчанию.
        if DeclarationsAdapter.source_id in settings.enabled_source_ids:
            await seed_declarations(session, DeclarationsAdapter())
    yield


app = FastAPI(
    title="Код прозрачности — API аналитики рисков",
    version=APP_VERSION,
    lifespan=lifespan,
)

# CORS: Tauri-окно (tauri://localhost) и Vite-dev (localhost:1420) обращаются к API
app.add_middleware(GZipMiddleware, minimum_size=1000)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Total-Count", "X-Request-ID", "ETag", "Retry-After"],
)

app.include_router(entities_router)
app.include_router(risk_router)
app.include_router(graph_router)
app.include_router(report_router)
app.include_router(expert_router)
app.include_router(agent_router)
app.include_router(legal_router)
app.include_router(decisions_router)
app.include_router(declarations_router)
app.include_router(documents_router)
app.include_router(meta_router)
app.include_router(audit_router)
app.include_router(auth_router)
app.include_router(imports_router)

logger = logging.getLogger("transparency.request")


@app.middleware("http")
async def api_token_guard(request: Request, call_next):
    """Роли для мутаций. Без токенов контур работает локально и без проверок."""
    required = required_role(request.method, request.url.path)
    if required is not None:
        role = request_role(request)
        if role is None:
            return JSONResponse(status_code=401,
                                content={"detail": "Неверный или отсутствующий API-токен"})
        if not has_role(role, required):
            return JSONResponse(
                status_code=403,
                content={"detail": f"Недостаточно прав: требуется роль {required}"},
            )
        request.state.role = role
    else:
        request.state.role = request_role(request)
    return await call_next(request)


_ETAG_PREFIXES = (
    "/api/v1/graph",
    "/api/v1/signals",
    "/api/v1/laws",
    "/api/v1/legal/acts",
)
_RATE_PREFIXES = (
    "/api/v1/graph",
    "/api/v1/signals",
    "/api/v1/agent",
    "/api/v1/report",
)
_rate_hits: dict[tuple[str, str], deque[float]] = {}


@app.middleware("http")
async def cache_headers(request: Request, call_next):
    """ETag для дорогих чтений: повторный запрос с If-None-Match получает 304."""
    response = await call_next(request)
    path = request.url.path
    if request.method != "GET" or response.status_code != 200:
        return response
    if not path.startswith(_ETAG_PREFIXES):
        return response
    if not response.headers.get("content-type", "").startswith("application/json"):
        return response

    body = b"".join([chunk async for chunk in response.body_iterator])
    etag = '"' + hashlib.sha1(body).hexdigest() + '"'
    headers = dict(response.headers)
    headers["ETag"] = etag
    headers.pop("content-length", None)
    if etag in {value.strip() for value in request.headers.get("if-none-match", "").split(",")}:
        return Response(status_code=304, headers=headers, background=response.background)
    return Response(content=body, status_code=response.status_code, headers=headers,
                    media_type=response.media_type, background=response.background)


@app.middleware("http")
async def rate_limit(request: Request, call_next):
    """Опциональный лимит на дорогие чтения. APP_RATE_LIMIT_PER_MINUTE=0 — выключен."""
    limit = settings.rate_limit_per_minute
    if limit > 0 and request.method == "GET" and request.url.path.startswith(_RATE_PREFIXES):
        client = request.client.host if request.client else "local"
        key = (client, request.url.path)
        now = time.monotonic()
        hits = _rate_hits.setdefault(key, deque())
        while hits and now - hits[0] > 60:
            hits.popleft()
        if len(hits) >= limit:
            retry_after = max(1, int(60 - (now - hits[0])))
            return JSONResponse(
                status_code=429,
                headers={"Retry-After": str(retry_after)},
                content={"detail": "Превышен лимит запросов, повторите позже"},
            )
        hits.append(now)
    return await call_next(request)


@app.middleware("http")
async def request_context(request: Request, call_next):
    """Request-id и структурная строка лога без персональных данных и токенов."""
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:16]
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("request failed", extra={"request_id": request_id,
                                                  "path": request.url.path})
        raise
    duration_ms = round((time.perf_counter() - started) * 1000, 1)
    response.headers["X-Request-ID"] = request_id
    logger.info("%s %s -> %s %.1fms", request.method, request.url.path,
                response.status_code, duration_ms,
                extra={"request_id": request_id, "duration_ms": duration_ms})
    return response


@app.get("/health")
async def health():
    return {"status": "ok", "app": settings.app_name, "version": APP_VERSION}


@app.get("/health/live")
async def health_live():
    return {"status": "ok"}


@app.get("/health/ready")
async def health_ready():
    from sqlalchemy import text
    try:
        async with async_session() as session:
            await session.execute(text("SELECT 1"))
    except Exception as exc:  # статус готовности виден в ответе
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "detail": str(exc)[:200]},
        )
    return {"status": "ready", "database": "ok"}
