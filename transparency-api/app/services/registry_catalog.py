"""Каталог форматов импорта реестров.

Формат — это описание полей и правил нормализации. Один и тот же каталог
используют API, предпросмотр, импорт и интерфейс «Реестры». Добавление нового
реестра = добавить `FormatSpec` здесь, ядро и API менять не нужно.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class FieldSpec:
    key: str
    label: str
    type: str = "text"  # text | number | int | bool | date
    required: bool = False
    example: str = ""
    aliases: tuple[str, ...] = ()
    description: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "type": self.type,
            "required": self.required,
            "example": self.example,
            "aliases": list(self.aliases),
            "description": self.description,
        }


@dataclass(frozen=True)
class FormatSpec:
    id: str
    title: str
    description: str
    target: str
    fields: tuple[FieldSpec, ...]
    sample: tuple[dict[str, str], ...] = field(default_factory=tuple)
    capabilities: tuple[str, ...] = ()

    def field(self, key: str) -> FieldSpec | None:
        return next((item for item in self.fields if item.key == key), None)

    @property
    def required_keys(self) -> list[str]:
        return [item.key for item in self.fields if item.required]

    @property
    def sample_rows(self) -> list[dict[str, str]]:
        return [dict(row) for row in self.sample]

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "target": self.target,
            "capabilities": list(self.capabilities),
            "fields": [item.as_dict() for item in self.fields],
            "required": self.required_keys,
            "sample": self.sample_rows,
        }


CONTRACTS = FormatSpec(
    id="contracts",
    title="Реестр контрактов",
    description=(
        "Связи «заказчик → поставщик» с суммой, датой и предметом. "
        "После импорта контракты видны в разделах «Контракты», «Сигналы» и «Сеть»."
    ),
    target="relations",
    capabilities=("contracts",),
    fields=(
        FieldSpec("customer_inn", "ИНН заказчика", "text", True, "7700000001",
                  ("инн заказчика", "заказчик инн", "customer inn", "customer_inn"),
                  "Идентификатор заказчика. Если ИНН нет — используйте название."),
        FieldSpec("customer_name", "Наименование заказчика", "text", True,
                  "ГБУ «Пример»", ("заказчик", "наименование заказчика", "customer_name")),
        FieldSpec("supplier_inn", "ИНН поставщика", "text", True, "7800000001",
                  ("инн поставщика", "поставщик инн", "supplier inn", "supplier_inn")),
        FieldSpec("supplier_name", "Наименование поставщика", "text", True,
                  "ООО «Поставщик»", ("поставщик", "наименование поставщика",
                                      "supplier_name")),
        FieldSpec("amount", "Сумма контракта, ₽", "number", True, "1250000.00",
                  ("сумма", "цена", "amount", "price", "contract_amount")),
        FieldSpec("contract_number", "Номер контракта", "text", False, "К-2025-001",
                  ("номер", "номер контракта", "contract_number", "number")),
        FieldSpec("date", "Дата контракта", "date", False, "2025-03-14",
                  ("дата", "date", "contract_date")),
        FieldSpec("subject", "Предмет контракта", "text", False,
                  "Поставка оборудования", ("предмет", "subject")),
        FieldSpec("advance_share", "Доля аванса, 0…1", "number", False, "0.35",
                  ("аванс", "доля аванса", "advance_share")),
    ),
    sample=(
        {
            "customer_inn": "7700000001",
            "customer_name": "ГБУ «Пример»",
            "supplier_inn": "7800000001",
            "supplier_name": "ООО «Поставщик»",
            "amount": "1250000.00",
            "contract_number": "К-2025-001",
            "date": "2025-03-14",
            "subject": "Поставка оборудования",
            "advance_share": "0.35",
        },
        {
            "customer_inn": "7700000001",
            "customer_name": "ГБУ «Пример»",
            "supplier_inn": "7800000002",
            "supplier_name": "ООО «Второй поставщик»",
            "amount": "480000.00",
            "contract_number": "К-2025-002",
            "date": "2025-11-20",
            "subject": "Ремонт помещений",
            "advance_share": "0.1",
        },
    ),
)

TENDERS = FormatSpec(
    id="tenders",
    title="Процедуры закупок",
    description=(
        "Конкурентные процедуры: заказчик, предмет, способ, срок подачи и "
        "начальная цена. Заявки загружаются отдельным форматом «bids»."
    ),
    target="tenders",
    capabilities=("tenders",),
    fields=(
        FieldSpec("tender_id", "ID процедуры", "text", True, "T-001",
                  ("id процедуры", "номер процедуры", "tender_id", "procedure_id"),
                  "Стабильный идентификатор: по нему связываются заявки."),
        FieldSpec("customer_inn", "ИНН заказчика", "text", True, "7700000001",
                  ("инн заказчика", "customer_inn")),
        FieldSpec("customer_name", "Наименование заказчика", "text", True,
                  "ГБУ «Пример»", ("заказчик", "customer_name")),
        FieldSpec("subject", "Предмет закупки", "text", True, "Поставка оборудования",
                  ("предмет", "subject")),
        FieldSpec("procedure", "Способ закупки", "text", False, "аукцион",
                  ("способ", "procedure", "тип процедуры")),
        FieldSpec("date", "Дата процедуры", "date", False, "2025-04-01",
                  ("дата", "date")),
        FieldSpec("submission_days", "Срок подачи, дней", "int", False, "20",
                  ("срок подачи", "submission_days")),
        FieldSpec("start_price", "Начальная цена, ₽", "number", False, "1300000.00",
                  ("начальная цена", "нмцк", "start_price")),
    ),
    sample=(
        {
            "tender_id": "T-001",
            "customer_inn": "7700000001",
            "customer_name": "ГБУ «Пример»",
            "subject": "Поставка оборудования",
            "procedure": "аукцион",
            "date": "2025-04-01",
            "submission_days": "20",
            "start_price": "1300000.00",
        },
    ),
)

BIDS = FormatSpec(
    id="bids",
    title="Заявки на процедуры",
    description=(
        "Заявки участников: цена, победа и допуск. Нужны для индикаторов "
        "сговора C1–C4. Процедура находится по ID из формата «tenders»."
    ),
    target="bids",
    capabilities=("bids",),
    fields=(
        FieldSpec("tender_id", "ID процедуры", "text", True, "T-001",
                  ("id процедуры", "номер процедуры", "tender_id")),
        FieldSpec("supplier_inn", "ИНН поставщика", "text", True, "7800000001",
                  ("инн поставщика", "supplier_inn")),
        FieldSpec("supplier_name", "Наименование поставщика", "text", True,
                  "ООО «Поставщик»", ("поставщик", "supplier_name")),
        FieldSpec("price", "Цена заявки, ₽", "number", True, "1200000.00",
                  ("цена", "price", "bid_price")),
        FieldSpec("is_winner", "Победитель", "bool", False, "да",
                  ("победитель", "is_winner", "winner")),
        FieldSpec("admitted", "Допущена к участию", "bool", False, "да",
                  ("допуск", "допущена", "admitted")),
    ),
    sample=(
        {
            "tender_id": "T-001",
            "supplier_inn": "7800000001",
            "supplier_name": "ООО «Поставщик»",
            "price": "1200000.00",
            "is_winner": "да",
            "admitted": "да",
        },
        {
            "tender_id": "T-001",
            "supplier_inn": "7800000002",
            "supplier_name": "ООО «Второй поставщик»",
            "price": "1205000.00",
            "is_winner": "нет",
            "admitted": "нет",
        },
    ),
)

DECLARATIONS = FormatSpec(
    id="declarations",
    title="Декларации о доходах",
    description=(
        "Строка — человек и год. Суммы агрегируются, детали сохраняются в "
        "атрибутах. Расхождения D1–D3 остаются гипотезами для проверки."
    ),
    target="declarations",
    capabilities=("declarations",),
    fields=(
        FieldSpec("person_id", "ID человека", "text", True, "P-001",
                  ("id человека", "person_id", "табельный номер")),
        FieldSpec("person_name", "ФИО", "text", True, "Иванов Иван Иванович",
                  ("фио", "person_name", "name")),
        FieldSpec("year", "Год", "int", True, "2024",
                  ("год", "year", "отчётный год")),
        FieldSpec("income_total", "Доход, ₽", "number", False, "1200000.00",
                  ("доход", "income", "income_total")),
        FieldSpec("expenses_total", "Расходы, ₽", "number", False, "900000.00",
                  ("расходы", "expenses", "expenses_total")),
        FieldSpec("property_value", "Имущество, ₽", "number", False, "2500000.00",
                  ("имущество", "property", "property_value")),
        FieldSpec("liabilities_total", "Обязательства, ₽", "number", False, "300000.00",
                  ("обязательства", "liabilities", "liabilities_total")),
        FieldSpec("position", "Должность", "text", False, "Начальник отдела",
                  ("должность", "position")),
        FieldSpec("org_inn", "ИНН организации", "text", False, "7700000001",
                  ("инн организации", "org_inn")),
        FieldSpec("org_name", "Организация", "text", False, "ГБУ «Пример»",
                  ("организация", "org_name")),
    ),
    sample=(
        {
            "person_id": "P-001",
            "person_name": "Иванов Иван Иванович",
            "year": "2024",
            "income_total": "1200000.00",
            "expenses_total": "900000.00",
            "property_value": "2500000.00",
            "liabilities_total": "300000.00",
            "position": "Начальник отдела",
            "org_inn": "7700000001",
            "org_name": "ГБУ «Пример»",
        },
    ),
)

RELATIONS = FormatSpec(
    id="relations",
    title="Универсальные связи",
    description=(
        "Произвольный реестр связей: источник → цель с типом и весом. "
        "Подходит для кадровых, аффилированных и иных выгрузок без отдельного формата."
    ),
    target="relations",
    capabilities=("relations",),
    fields=(
        FieldSpec("source_name", "Источник: название", "text", True, "ООО «Альфа»",
                  ("источник", "source_name", "from_name")),
        FieldSpec("source_type", "Источник: тип", "text", False, "org",
                  ("тип источника", "source_type"),
                  "org — организация, person — физическое лицо."),
        FieldSpec("source_external_id", "Источник: идентификатор", "text", False,
                  "7700000001", ("инн источника", "source_external_id")),
        FieldSpec("target_name", "Цель: название", "text", True, "ООО «Бета»",
                  ("цель", "target_name", "to_name")),
        FieldSpec("target_type", "Цель: тип", "text", False, "org",
                  ("тип цели", "target_type")),
        FieldSpec("target_external_id", "Цель: идентификатор", "text", False,
                  "7800000001", ("инн цели", "target_external_id")),
        FieldSpec("relation_type", "Тип связи", "text", True, "связан_с",
                  ("связь", "relation_type", "тип связи")),
        FieldSpec("weight", "Вес связи", "number", False, "1.0",
                  ("вес", "weight")),
        FieldSpec("amount", "Сумма, ₽", "number", False, "0",
                  ("сумма", "amount")),
        FieldSpec("date", "Дата", "date", False, "2025-01-15",
                  ("дата", "date")),
        FieldSpec("subject", "Описание", "text", False, "Совместное участие",
                  ("описание", "subject")),
    ),
    sample=(
        {
            "source_name": "ООО «Альфа»",
            "source_type": "org",
            "source_external_id": "7700000001",
            "target_name": "ООО «Бета»",
            "target_type": "org",
            "target_external_id": "7800000001",
            "relation_type": "связан_с",
            "weight": "1.0",
            "amount": "0",
            "date": "2025-01-15",
            "subject": "Совместное участие",
        },
    ),
)

FORMATS: tuple[FormatSpec, ...] = (
    CONTRACTS,
    TENDERS,
    BIDS,
    DECLARATIONS,
    RELATIONS,
)

_BY_ID = {item.id: item for item in FORMATS}


def get_format(format_id: str) -> FormatSpec | None:
    return _BY_ID.get(format_id)


def formats_catalog() -> list[dict[str, Any]]:
    return [item.as_dict() for item in FORMATS]
