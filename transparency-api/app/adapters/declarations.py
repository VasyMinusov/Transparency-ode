"""Синтетический адаптер деклараций: доходы, расходы, имущество, обязательства.

Реальная декларационная база не подключена. Адаптер включается только явно:
APP_ENABLED_SOURCES=procurement_mock,tenders_mock,declarations_mock.
Данные содержат персональные сведения, поэтому в демо — только вымышленные лица.
"""
import json
from typing import ClassVar

from app.adapters.base import BaseAdapter
from app.adapters.procurement import DATA_DIR

SOURCE = "declarations_mock"


class DeclarationsAdapter(BaseAdapter):
    source_id = "declarations_mock"
    title = "Декларации о доходах (синтетический макет)"
    capabilities: ClassVar[set[str]] = {
        "income", "expenses", "property", "liabilities", "relatives",
    }
    source_name = SOURCE

    def available(self) -> tuple[bool, str]:
        path = DATA_DIR / "declarations.json"
        if path.is_file():
            return True, "Синтетический мок; реальная декларационная база не подключена"
        return False, "Файл data/mock_registries/declarations.json не найден"

    def load(self) -> list[dict]:
        """Декларации не являются связями графа. Используйте load_rows()."""
        return []

    def load_rows(self) -> list[dict]:
        """Нормализованные строки деклараций: одна строка — человек и год."""
        raw = json.loads((DATA_DIR / "declarations.json").read_text(encoding="utf-8"))
        rows: list[dict] = []
        for person in raw.get("persons", []):
            for declaration in person.get("declarations", []):
                income = declaration.get("income", {})
                expenses = declaration.get("expenses", {})
                property_items = declaration.get("property", [])
                liabilities = declaration.get("liabilities", [])
                rows.append({
                    "person_external_id": person["id"],
                    "person_name": person["name"],
                    "year": int(declaration["year"]),
                    "income_total": float(sum(income.values())),
                    "expenses_total": float(sum(expenses.values())),
                    "property_value": float(sum(item["value"] for item in property_items)),
                    "liabilities_total": float(sum(item["value"] for item in liabilities)),
                    "attributes": {
                        "synthetic": True,
                        "data_source": SOURCE,
                        "position": person.get("position", ""),
                        "org_inn": person.get("org_inn", ""),
                        "org_name": person.get("org_name", ""),
                        "income": income,
                        "expenses": expenses,
                        "property": property_items,
                        "liabilities": liabilities,
                        "relatives": person.get("relatives", []),
                    },
                    "data_source": SOURCE,
                })
        return rows
