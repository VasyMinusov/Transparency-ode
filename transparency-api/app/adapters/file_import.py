"""Импорт файловых выгрузок реестров (CSV/JSON).

Точка входа для реального реестра: файл нормализуется в тот же контракт связи,
что и моки. Сетевой доступ не выполняется.
"""
import csv
import json
from pathlib import Path
from typing import ClassVar

from app.adapters.base import BaseAdapter


class FileImportAdapter(BaseAdapter):
    source_id = "file_import"
    title = "Импорт файловой выгрузки"
    capabilities: ClassVar[set[str]] = {"contracts"}

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.source_name = f"file:{self.path.name}"

    def available(self) -> tuple[bool, str]:
        return self.path.is_file(), f"Файл: {self.path}"

    def load(self) -> list[dict]:
        if self.path.suffix.lower() == ".json":
            rows = json.loads(self.path.read_text(encoding="utf-8"))
        else:
            with self.path.open(encoding="utf-8", newline="") as fh:
                rows = list(csv.DictReader(fh))
        return [self._normalize(r) for r in rows]

    def _normalize(self, row: dict) -> dict:
        amount = float(str(row.get("amount", 0)).replace(" ", "").replace(",", "."))
        return {
            "source": {
                "name": row.get("customer_name", "Заказчик"),
                "type": "org",
                "external_id": row.get("customer_inn"),
                "attributes": {"data_source": self.source_name},
            },
            "target": {
                "name": row.get("supplier_name", "Поставщик"),
                "type": "org",
                "external_id": row.get("supplier_inn"),
                "attributes": {"data_source": self.source_name},
            },
            "relation_type": "заключен_контракт",
            "weight": round(amount / 1_000_000, 4),
            "attributes": {
                "contract_number": row.get("contract_number", ""),
                "amount": amount,
                "date": row.get("date", ""),
                "subject": row.get("subject", ""),
                "data_source": self.source_name,
            },
        }
