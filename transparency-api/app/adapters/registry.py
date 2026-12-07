"""Реестр источников данных.

Точка входа для внешнего реестра: реализовать BaseAdapter и добавить экземпляр
в _ADAPTERS. Включение — через APP_ENABLED_SOURCES.
"""
from app.adapters.base import BaseAdapter
from app.adapters.declarations import DeclarationsAdapter
from app.adapters.hr import HrAdapter
from app.adapters.procurement import ProcurementAdapter
from app.adapters.tenders import TendersAdapter
from app.core.config import settings

_ADAPTERS: dict[str, BaseAdapter] = {
    ProcurementAdapter.source_id: ProcurementAdapter(),
    TendersAdapter.source_id: TendersAdapter(),
    HrAdapter.source_id: HrAdapter(),
    DeclarationsAdapter.source_id: DeclarationsAdapter(),
}


def get_adapter(source_id: str) -> BaseAdapter | None:
    return _ADAPTERS.get(source_id)


def enabled_adapters() -> list[BaseAdapter]:
    enabled = settings.enabled_source_ids
    return [a for sid, a in _ADAPTERS.items() if sid in enabled]


def sources_status() -> list[dict]:
    enabled = settings.enabled_source_ids
    rows = []
    for sid, adapter in _ADAPTERS.items():
        ok, detail = adapter.available()
        rows.append({
            "id": sid,
            "title": adapter.title,
            "capabilities": sorted(adapter.capabilities),
            "enabled": sid in enabled,
            "available": ok,
            "detail": detail,
        })
    return rows
