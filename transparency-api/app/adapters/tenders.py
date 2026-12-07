"""Адаптер тендеров: читает мок tenders.json; дальше — замена на ЕИС при наличии доступа."""
import json
from functools import lru_cache
from pathlib import Path
from typing import ClassVar

from app.adapters.base import BaseAdapter


def _find_data_dir() -> Path:
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "data" / "mock_registries"
        if candidate.is_dir():
            return candidate
    raise FileNotFoundError("data/mock_registries не найден")


@lru_cache(maxsize=1)
def _load_raw() -> dict:
    """Файл читается один раз за процесс: импорт и сид не дублируют I/O."""
    return json.loads((_find_data_dir() / "tenders.json").read_text(encoding="utf-8"))


class TendersAdapter(BaseAdapter):
    source_id = "tenders_mock"
    title = "Процедуры закупок (синтетический макет)"
    capabilities: ClassVar[set[str]] = {"tenders"}
    source_name = "tenders_mock"

    def load_tenders(self) -> list[dict]:
        return _load_raw()["tenders"]

    def load_bids(self) -> list[dict]:
        return _load_raw()["bids"]

    def load(self) -> list[dict]:  # контрактный контракт BaseAdapter здесь не используется
        return []
