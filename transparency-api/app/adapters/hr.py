"""Синтетический кадровый адаптер: сотрудники, родственники, прошлые места работы.

Реальная кадровая база не подключена. Адаптер включается только явно:
APP_ENABLED_SOURCES=procurement_mock,tenders_mock,hr_mock.
Правила конфликта интересов — гипотезы для проверки человеком, не выводы.
"""
import json
from typing import ClassVar

from app.adapters.base import BaseAdapter
from app.adapters.procurement import DATA_DIR

SOURCE = "hr_mock"


class HrAdapter(BaseAdapter):
    source_id = "hr_mock"
    title = "Кадровый реестр (синтетический макет)"
    capabilities: ClassVar[set[str]] = {"employees", "relatives", "employment_history"}
    source_name = SOURCE

    def available(self) -> tuple[bool, str]:
        path = DATA_DIR / "hr.json"
        if path.is_file():
            return True, "Синтетический мок; реальная кадровая база не подключена"
        return False, "Файл data/mock_registries/hr.json не найден"

    def load(self) -> list[dict]:
        raw = json.loads((DATA_DIR / "hr.json").read_text(encoding="utf-8"))
        people = {row["id"]: row for row in raw.get("employees", [])}
        relations: list[dict] = []

        for person in people.values():
            relations.append(self._employment(person, "работает_в", {
                "position": person.get("position", ""),
                "from": person.get("hired"),
                "data_source": SOURCE,
            }))

        for row in raw.get("previous", []):
            person = people.get(row["person"])
            if not person:
                continue
            relations.append({
                "source": self._person(person),
                "target": self._org(row["org_inn"], row["org_name"]),
                "relation_type": "работал_в",
                "weight": 1.0,
                "attributes": {"until": row.get("until"), "data_source": SOURCE},
            })

        for row in raw.get("relatives", []):
            person = people.get(row["person"])
            relative = people.get(row["relative"])
            if not person or not relative:
                continue
            relations.append({
                "source": self._person(person),
                "target": self._person(relative),
                "relation_type": "родственник",
                "weight": 1.0,
                "attributes": {"kind": row.get("kind", "родственник"),
                               "data_source": SOURCE},
            })
        return relations

    def _employment(self, person: dict, relation_type: str, attributes: dict) -> dict:
        return {
            "source": self._person(person),
            "target": self._org(person["org_inn"], person["org_name"]),
            "relation_type": relation_type,
            "weight": 1.0,
            "attributes": attributes,
        }

    @staticmethod
    def _person(person: dict) -> dict:
        return {
            "name": person["name"],
            "type": "person",
            "external_id": person["id"],
            "attributes": {
                "position": person.get("position", ""),
                "synthetic": True,
                "data_source": SOURCE,
            },
        }

    @staticmethod
    def _org(inn: str, name: str) -> dict:
        return {
            "name": name,
            "type": "org",
            "external_id": inn,
            "attributes": {"synthetic": True, "data_source": SOURCE},
        }
