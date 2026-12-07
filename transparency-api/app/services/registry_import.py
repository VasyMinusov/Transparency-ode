"""Импорт файловых выгрузок реестров: разбор, сопоставление и запись.

Модуль не делает сетевых запросов. CSV/JSON нормализуются в доменные строки,
проверяются и только затем попадают в БД. Ошибки строк не останавливают импорт
целиком: корректные строки загружаются, проблемные возвращаются в отчёте.
"""
from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.declaration import Declaration
from app.models.entity import Entity
from app.models.tender import Bid, Tender
from app.services.registry_catalog import FieldSpec, FormatSpec
from app.services.seed import persist_relations

MAX_ROWS = 50_000
MAX_ISSUES = 200
MAX_PREVIEW_ROWS = 8
RELATION_CONTRACT = "заключен_контракт"
BOOL_TRUE = {"1", "да", "yes", "true", "истина", "y", "д"}
BOOL_FALSE = {"0", "нет", "no", "false", "ложь", "n", "н"}


class ImportFileError(ValueError):
    """Файл не удалось разобрать или формат не поддержан."""


@dataclass
class ParsedImport:
    columns: list[str]
    mapping: dict[str, str | None]
    rows: list[dict[str, Any]]
    valid_rows: list[dict[str, Any]]
    invalid_rows: int
    issues: list[dict[str, Any]]
    missing_required: list[str]
    ignored_columns: list[str]
    file_format: str

    def preview(self) -> list[dict[str, str]]:
        return [
            {key: _display(value) for key, value in row.items()}
            for row in self.valid_rows[:MAX_PREVIEW_ROWS]
        ]


def normalize_header(value: str) -> str:
    text = str(value or "").strip().casefold().replace("ё", "е")
    return re.sub(r"[^0-9a-zа-я]+", "", text)


def detect_mapping(spec: FormatSpec, columns: list[str]) -> dict[str, str | None]:
    """Сопоставить поля формата с колонками файла по ключу, подписи и синонимам."""
    by_normalized = {normalize_header(column): column for column in columns}
    mapping: dict[str, str | None] = {}
    for item in spec.fields:
        candidates = (item.key, item.label, *item.aliases)
        mapping[item.key] = next(
            (by_normalized[normalize_header(name)] for name in candidates
             if normalize_header(name) in by_normalized),
            None,
        )
    return mapping


def _clean_mapping(spec: FormatSpec, mapping: dict[str, Any] | None,
                   columns: list[str]) -> dict[str, str | None]:
    base = detect_mapping(spec, columns)
    if mapping is None:
        return base
    known = set(columns)
    cleaned: dict[str, str | None] = {}
    for item in spec.fields:
        if item.key not in mapping:
            cleaned[item.key] = base.get(item.key)
            continue
        raw = mapping.get(item.key)
        value = str(raw).strip() if raw not in (None, "") else None
        # Явный null означает «не импортировать»; неизвестная колонка — авто.
        cleaned[item.key] = value if value is None or value in known else base.get(item.key)
    return cleaned


def parse_file(content: bytes, filename: str) -> tuple[list[dict[str, str]], str, str]:
    """Вернуть строки, формат (csv/json) и разделитель CSV."""
    if len(content) > 10 * 1024 * 1024:
        raise ImportFileError("файл больше 10 МБ")
    suffix = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    text = _decode(content)
    if suffix == "json" or text.lstrip().startswith(("[", "{")):
        rows = _parse_json(text)
        return rows, "json", ""
    rows, delimiter = _parse_csv(text)
    return rows, "csv", delimiter


def _decode(content: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1251"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ImportFileError("не удалось определить кодировку; сохраните файл в UTF-8")


def _parse_json(text: str) -> list[dict[str, str]]:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ImportFileError(f"некорректный JSON: {exc.msg}") from exc
    if isinstance(payload, dict):
        for key in ("data", "rows", "items", "records"):
            if isinstance(payload.get(key), list):
                payload = payload[key]
                break
        else:
            lists = [value for value in payload.values() if isinstance(value, list)]
            payload = lists[0] if lists else [payload]
    if not isinstance(payload, list):
        raise ImportFileError("JSON должен быть массивом объектов")
    rows: list[dict[str, str]] = []
    for item in payload:
        if not isinstance(item, dict):
            raise ImportFileError("элементы JSON должны быть объектами")
        rows.append({str(key): "" if value is None else str(value)
                     for key, value in item.items()})
    return rows


def _parse_csv(text: str) -> tuple[list[dict[str, str]], str]:
    sample = text[:4096]
    delimiter = ","
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        delimiter = dialect.delimiter
    except csv.Error:
        for candidate in (";", "\t", "|"):
            if sample.count(candidate) > sample.count(delimiter):
                delimiter = candidate
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    if reader.fieldnames is None:
        raise ImportFileError("в CSV нет строки заголовков")
    return [
        {(key or "").strip(): "" if value is None else str(value)
         for key, value in row.items()}
        for row in reader
    ], delimiter


def _number(value: Any) -> float:
    text = str(value).strip().replace("\u00a0", " ").replace(" ", "")
    text = text.replace("₽", "").replace("руб.", "").replace("руб", "")
    text = text.replace(",", "") if "," in text and "." in text else text.replace(",", ".")
    return float(text)


def _date(value: Any) -> str:
    text = str(value).strip()
    for pattern in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%Y/%m/%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, pattern).date().isoformat()
        except ValueError:
            continue
    raise ValueError("ожидается дата ГГГГ-ММ-ДД или ДД.ММ.ГГГГ")


def _bool(value: Any) -> bool:
    text = str(value).strip().casefold()
    if text in BOOL_TRUE:
        return True
    if text in BOOL_FALSE:
        return False
    raise ValueError("ожидается да/нет")


def _coerce(item: FieldSpec, value: Any) -> Any:
    text = "" if value is None else str(value).strip()
    if text == "":
        return None if item.type != "text" else ""
    if item.type == "number":
        return _number(text)
    if item.type == "int":
        return int(_number(text))
    if item.type == "bool":
        return _bool(text)
    if item.type == "date":
        return _date(text)
    return text


def _display(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "да" if value else "нет"
    return str(value)


def normalize_rows(spec: FormatSpec, raw_rows: list[dict[str, str]],
                   mapping: dict[str, Any] | None) -> ParsedImport:
    columns = list(raw_rows[0].keys()) if raw_rows else []
    mapping = _clean_mapping(spec, mapping, columns)
    mapped_columns = {column for column in mapping.values() if column}
    ignored = [column for column in columns if column not in mapped_columns]
    missing_required = [item.key for item in spec.fields
                        if item.required and not mapping.get(item.key)]

    issues: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []
    valid_rows: list[dict[str, Any]] = []
    invalid_rows = 0

    for index, raw in enumerate(raw_rows[:MAX_ROWS], start=1):
        row: dict[str, Any] = {}
        row_has_error = False
        for item in spec.fields:
            column = mapping.get(item.key)
            value = raw.get(column, "") if column else ""
            try:
                coerced = _coerce(item, value)
            except (TypeError, ValueError) as exc:
                coerced = None
                row_has_error = True
                _issue(issues, index, item.key,
                       f"поле «{item.label}»: {exc}", "error")
            if item.required and (coerced is None or coerced == ""):
                row_has_error = True
                _issue(issues, index, item.key,
                       f"обязательное поле «{item.label}» не заполнено", "error")
            row[item.key] = coerced
        rows.append(row)
        if row_has_error:
            invalid_rows += 1
        else:
            valid_rows.append(row)

    if len(raw_rows) > MAX_ROWS:
        _issue(issues, MAX_ROWS + 1, "", f"обработаны первые {MAX_ROWS} строк", "warning")

    for key in missing_required:
        item = spec.field(key)
        _issue(issues, 0, key,
               f"колонка для «{item.label if item else key}» не сопоставлена", "error")

    return ParsedImport(
        columns=columns,
        mapping=mapping,
        rows=rows,
        valid_rows=valid_rows,
        invalid_rows=invalid_rows,
        issues=issues,
        missing_required=missing_required,
        ignored_columns=ignored,
        file_format="",
    )


def _issue(target: list[dict[str, Any]], row: int, field: str,
           message: str, severity: str) -> None:
    if len(target) < MAX_ISSUES:
        target.append({"row": row, "field": field,
                       "message": message, "severity": severity})


def build_parsed(content: bytes, filename: str, spec: FormatSpec,
                 mapping: dict[str, Any] | None) -> ParsedImport:
    raw_rows, file_format, _delimiter = parse_file(content, filename)
    if not raw_rows:
        raise ImportFileError("в файле нет строк данных")
    parsed = normalize_rows(spec, raw_rows, mapping)
    parsed.file_format = file_format
    return parsed


def _source_name(filename: str) -> str:
    base = filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    return f"import:{base}"


def _external(value: str | None, fallback: str) -> str:
    text = (value or "").strip()
    if text:
        return text
    slug = re.sub(r"[^0-9a-zа-я]+", "-", fallback.casefold()).strip("-")
    return f"name:{slug or 'unnamed'}"


async def _entity(session: AsyncSession, *, name: str, entity_type: str,
                  external_id: str, attributes: dict, cache: dict) -> tuple[Entity, bool]:
    key = (entity_type, external_id)
    entity = cache.get(key)
    if entity is not None:
        return entity, False
    entity = (await session.execute(
        select(Entity).where(Entity.entity_type == entity_type,
                             Entity.external_id == external_id).limit(1)
    )).scalar_one_or_none()
    created = entity is None
    if entity is None:
        entity = Entity(name=name, entity_type=entity_type,
                        external_id=external_id, attributes=attributes)
        session.add(entity)
        await session.flush()
    else:
        merged = dict(entity.attributes or {})
        for field, value in attributes.items():
            if value is not None and field not in merged:
                merged[field] = value
        entity.attributes = merged
    cache[key] = entity
    return entity, created


async def apply_import(session: AsyncSession, spec: FormatSpec,
                       rows: list[dict[str, Any]], filename: str) -> dict[str, int]:
    """Записать нормализованные строки. Вызывающий коммитит транзакцию."""
    source = _source_name(filename)
    if spec.target in ("relations", "contracts"):
        relations = [_relation_row(row, source, filename, contracts=spec.id == "contracts")
                     for row in rows]
        entities_created, relations_created = await persist_relations(session, relations)
        return {"rows_imported": len(relations),
                "entities_created": entities_created,
                "relations_created": relations_created}

    cache: dict[tuple[str, str], Entity] = {}
    imported = 0
    entities_created = 0
    issues: list[dict[str, Any]] = []

    if spec.target == "tenders":
        external_ids = [str(row["tender_id"]) for row in rows]
        existing_tenders = {
            item.external_id: item
            for item in (await session.execute(
                select(Tender).where(Tender.external_id.in_(external_ids))
            )).scalars().all()
        }
        for row in rows:
            external_id = str(row["tender_id"])
            customer, created = await _entity(
                session, name=row["customer_name"], entity_type="org",
                external_id=_external(row.get("customer_inn"), row["customer_name"]),
                attributes={"data_source": source}, cache=cache,
            )
            entities_created += int(created)
            attrs = {"data_source": source, "import_file": filename}
            tender = existing_tenders.get(external_id)
            if tender is None:
                tender = Tender(external_id=external_id, customer_id=customer.id,
                                subject=row["subject"], procedure="",
                                date="", submission_days=20, start_price=0.0,
                                attributes=attrs)
                session.add(tender)
                existing_tenders[external_id] = tender
            tender.customer_id = customer.id
            tender.subject = row["subject"] or tender.subject
            tender.procedure = row.get("procedure") or tender.procedure or "не указан"
            tender.date = row.get("date") or tender.date or ""
            tender.submission_days = int(row.get("submission_days") or
                                         tender.submission_days or 20)
            tender.start_price = float(row.get("start_price") or tender.start_price or 0)
            tender.attributes = {**(tender.attributes or {}), **attrs}
            imported += 1
        await session.flush()
        return {"rows_imported": imported, "entities_created": entities_created,
                "relations_created": 0, "issues": issues}

    if spec.target == "bids":
        tender_ids = {str(row["tender_id"]) for row in rows}
        tender_by_external = {
            item.external_id: item
            for item in (await session.execute(
                select(Tender).where(Tender.external_id.in_(tender_ids))
            )).scalars().all()
        }
        tender_keys = [item.id for item in tender_by_external.values()]
        existing_bids = {
            (item.tender_id, item.supplier_id): item
            for item in (await session.execute(
                select(Bid).where(Bid.tender_id.in_(tender_keys))
            )).scalars().all()
        } if tender_keys else {}
        for index, row in enumerate(rows, start=1):
            tender = tender_by_external.get(str(row["tender_id"]))
            if tender is None:
                _issue(issues, index, "tender_id",
                       f"процедура {row['tender_id']} не найдена; сначала загрузите формат tenders",
                       "error")
                continue
            supplier, created = await _entity(
                session, name=row["supplier_name"], entity_type="org",
                external_id=_external(row.get("supplier_inn"), row["supplier_name"]),
                attributes={"data_source": source}, cache=cache,
            )
            entities_created += int(created)
            bid = existing_bids.get((tender.id, supplier.id))
            previous = dict(bid.attributes or {}) if bid else {}
            attrs = {**previous,
                     "data_source": source, "import_file": filename,
                     "admitted": bool(row.get("admitted", True))}
            if bid is None:
                bid = Bid(tender_id=tender.id, supplier_id=supplier.id,
                          price=float(row["price"]),
                          is_winner=bool(row.get("is_winner")), attributes=attrs)
                session.add(bid)
                existing_bids[(tender.id, supplier.id)] = bid
            else:
                bid.price = float(row["price"])
                bid.is_winner = bool(row.get("is_winner"))
                bid.attributes = attrs
            imported += 1
        await session.flush()
        return {"rows_imported": imported, "entities_created": entities_created,
                "relations_created": 0, "issues": issues}

    if spec.target == "declarations":
        person_ids = {str(row["person_id"]) for row in rows}
        existing_declarations = {
            (item.person_external_id, item.year): item
            for item in (await session.execute(
                select(Declaration).where(Declaration.person_external_id.in_(person_ids))
            )).scalars().all()
        }
        for row in rows:
            person_id = str(row["person_id"])
            year = int(row["year"])
            item = existing_declarations.get((person_id, year))
            attrs = {
                "data_source": source,
                "import_file": filename,
                "position": row.get("position") or "",
                "org_inn": row.get("org_inn") or "",
                "org_name": row.get("org_name") or "",
            }
            values = {
                "person_name": row["person_name"],
                "income_total": float(row.get("income_total") or 0),
                "expenses_total": float(row.get("expenses_total") or 0),
                "property_value": float(row.get("property_value") or 0),
                "liabilities_total": float(row.get("liabilities_total") or 0),
                "attributes": attrs,
                "data_source": source,
            }
            if item is None:
                item = Declaration(person_external_id=person_id, year=year, **values)
                session.add(item)
                existing_declarations[(person_id, year)] = item
            else:
                for name, value in values.items():
                    setattr(item, name, value)
            imported += 1
        await session.flush()
        return {"rows_imported": imported, "entities_created": 0,
                "relations_created": 0, "issues": issues}

    raise ImportFileError(f"цель импорта «{spec.target}» не поддержана")


def _relation_row(row: dict[str, Any], source: str, filename: str,
                  *, contracts: bool) -> dict[str, Any]:
    if contracts:
        amount = float(row.get("amount") or 0)
        relation_type = RELATION_CONTRACT
        weight = round(amount / 1_000_000, 4)
        attributes = {
            "contract_number": row.get("contract_number") or "",
            "amount": amount,
            "date": row.get("date") or "",
            "subject": row.get("subject") or "",
            "advance_share": float(row.get("advance_share") or 0),
            "data_source": source,
            "import_file": filename,
        }
    else:
        amount = float(row.get("amount") or 0)
        relation_type = str(row.get("relation_type") or "связь")
        weight = float(row.get("weight") or 1.0)
        attributes = {
            "amount": amount,
            "date": row.get("date") or "",
            "subject": row.get("subject") or "",
            "data_source": source,
            "import_file": filename,
        }
    return {
        "source": {
            "name": row["customer_name"] if contracts else row["source_name"],
            "type": "org" if contracts else (row.get("source_type") or "org"),
            "external_id": _external(
                (row.get("customer_inn") if contracts else row.get("source_external_id")),
                row["customer_name"] if contracts else row["source_name"],
            ),
            "attributes": {"data_source": source},
        },
        "target": {
            "name": row["supplier_name"] if contracts else row["target_name"],
            "type": "org" if contracts else (row.get("target_type") or "org"),
            "external_id": _external(
                (row.get("supplier_inn") if contracts else row.get("target_external_id")),
                row["supplier_name"] if contracts else row["target_name"],
            ),
            "attributes": {"data_source": source},
        },
        "relation_type": relation_type,
        "weight": weight,
        "attributes": attributes,
    }
