"""Пользовательские форматы реестров: валидация JSON-схемы и хранение.

Схема формата — JSON-объект:

```json
{
  "id": "custom_contracts",
  "title": "Мой реестр",
  "description": "Необязательное описание",
  "target": "relations",
  "capabilities": ["contracts"],
  "fields": [
    {"key": "customer_inn", "label": "ИНН заказчика", "type": "text",
     "required": true, "example": "7700000001", "aliases": ["инн"]}
  ],
  "sample": [{"customer_inn": "7700000001"}]
}
```

Ключи встроенных форматов зарезервированы. Встроенные форматы нельзя
изменять или удалять через API.
"""
from __future__ import annotations

import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.registry_format import RegistryFormat
from app.services.registry_catalog import (
    FORMATS,
    FieldSpec,
    FormatSpec,
    get_format,
)

FIELD_TYPES = {"text", "number", "int", "bool", "date"}
TARGETS = {"relations", "tenders", "bids", "declarations"}
ID_RE = re.compile(r"^[a-z][a-z0-9_-]{1,63}$")
KEY_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")


class FormatValidationError(ValueError):
    """JSON-схема формата не прошла проверку."""

    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("; ".join(errors))


def _text(value: Any, name: str, errors: list[str], *, required: bool = False,
          limit: int = 500) -> str:
    text = str(value or "").strip()
    if required and not text:
        errors.append(f"{name}: обязательное значение")
    if len(text) > limit:
        errors.append(f"{name}: длиннее {limit} символов")
    return text


def _string_list(value: Any, name: str, errors: list[str]) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        errors.append(f"{name}: ожидается массив строк")
        return []
    result: list[str] = []
    for item in value:
        text = str(item or "").strip()
        if text:
            result.append(text)
    return result


def parse_format_payload(payload: dict[str, Any], *,
                         format_id: str | None = None,
                         allow_builtin_id: bool = False) -> FormatSpec:
    """Проверить JSON-схему и вернуть `FormatSpec`."""
    if not isinstance(payload, dict):
        raise FormatValidationError(["схема должна быть JSON-объектом"])

    errors: list[str] = []
    raw_id = _text(format_id or payload.get("id"), "id", errors, required=True, limit=64)
    if raw_id and not ID_RE.match(raw_id):
        errors.append("id: допустимы строчные латинские буквы, цифры, «-» и «_», "
                      "первый символ — буква, длина 2…64")
    if raw_id and get_format(raw_id) is not None and not allow_builtin_id:
        errors.append(f"id «{raw_id}» занят встроенным форматом")

    title = _text(payload.get("title"), "title", errors, required=True, limit=200)
    description = _text(payload.get("description"), "description", errors, limit=2000)
    target = _text(payload.get("target"), "target", errors, required=True, limit=32)
    if target and target not in TARGETS:
        errors.append("target: допустимо " + ", ".join(sorted(TARGETS)))
    capabilities = _string_list(payload.get("capabilities"), "capabilities", errors)

    raw_fields = payload.get("fields")
    fields: list[FieldSpec] = []
    if not isinstance(raw_fields, list) or not raw_fields:
        errors.append("fields: нужен непустой массив полей")
        raw_fields = []
    seen: set[str] = set()
    for index, item in enumerate(raw_fields):
        where = f"fields[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{where}: ожидается объект")
            continue
        key = _text(item.get("key"), f"{where}.key", errors, required=True, limit=64)
        if key and not KEY_RE.match(key):
            errors.append(f"{where}.key: допустимы строчные латинские буквы, цифры и «_»")
        if key in seen:
            errors.append(f"{where}.key: повтор ключа «{key}»")
        seen.add(key)
        label = _text(item.get("label"), f"{where}.label", errors,
                      required=True, limit=200)
        field_type = _text(item.get("type") or "text", f"{where}.type", errors,
                           required=True, limit=16)
        if field_type and field_type not in FIELD_TYPES:
            errors.append(f"{where}.type: допустимо " + ", ".join(sorted(FIELD_TYPES)))
        example = _text(item.get("example"), f"{where}.example", errors, limit=200)
        aliases = tuple(_string_list(item.get("aliases"), f"{where}.aliases", errors))
        description_field = _text(item.get("description"), f"{where}.description",
                                  errors, limit=1000)
        fields.append(FieldSpec(
            key=key,
            label=label,
            type=field_type or "text",
            required=bool(item.get("required")),
            example=example,
            aliases=aliases,
            description=description_field,
        ))

    raw_sample = payload.get("sample")
    sample: list[dict[str, str]] = []
    if raw_sample is not None:
        if not isinstance(raw_sample, list):
            errors.append("sample: ожидается массив объектов")
        else:
            for index, row in enumerate(raw_sample):
                if not isinstance(row, dict):
                    errors.append(f"sample[{index}]: ожидается объект")
                    continue
                sample.append({
                    str(key): "" if value is None else str(value)
                    for key, value in row.items()
                })
    if not sample:
        sample = [{item.key: item.example for item in fields}]

    if errors:
        raise FormatValidationError(errors)
    return FormatSpec(
        id=raw_id,
        title=title,
        description=description,
        target=target,
        fields=tuple(fields),
        sample=tuple(sample),
        capabilities=tuple(capabilities),
    )


def spec_from_row(row: RegistryFormat) -> FormatSpec:
    return FormatSpec(
        id=row.id,
        title=row.title,
        description=row.description,
        target=row.target,
        fields=tuple(
            FieldSpec(
                key=str(item.get("key", "")),
                label=str(item.get("label", "")),
                type=str(item.get("type", "text")),
                required=bool(item.get("required")),
                example=str(item.get("example", "")),
                aliases=tuple(str(alias) for alias in item.get("aliases", [])),
                description=str(item.get("description", "")),
            )
            for item in (row.fields or [])
        ),
        sample=tuple(dict(item) for item in (row.sample or [])),
        capabilities=tuple(str(item) for item in (row.capabilities or [])),
    )


async def list_custom_formats(session: AsyncSession) -> list[RegistryFormat]:
    stmt = select(RegistryFormat).order_by(RegistryFormat.title)
    return list((await session.execute(stmt)).scalars().all())


async def get_custom_format(session: AsyncSession, format_id: str) -> RegistryFormat | None:
    return await session.get(RegistryFormat, format_id)


async def resolve_format(session: AsyncSession, format_id: str) -> FormatSpec | None:
    """Встроенный или пользовательский формат по id."""
    builtin = get_format(format_id)
    if builtin is not None:
        return builtin
    row = await get_custom_format(session, format_id)
    return spec_from_row(row) if row is not None else None


async def catalog(session: AsyncSession) -> list[dict[str, Any]]:
    rows = await list_custom_formats(session)
    result: list[dict[str, Any]] = []
    for item in FORMATS:
        payload = item.as_dict()
        payload.update({"builtin": True, "origin": "builtin", "updated_at": None})
        result.append(payload)
    for row in rows:
        payload = spec_from_row(row).as_dict()
        payload.update({
            "builtin": False,
            "origin": "custom",
            "created_at": row.created_at,
            "updated_at": row.updated_at,
        })
        result.append(payload)
    return result


async def create_custom_format(session: AsyncSession, payload: dict[str, Any]) -> FormatSpec:
    spec = parse_format_payload(payload)
    if await get_custom_format(session, spec.id) is not None:
        raise FormatValidationError([f"id «{spec.id}» уже используется"])
    row = RegistryFormat(
        id=spec.id,
        title=spec.title,
        description=spec.description,
        target=spec.target,
        capabilities=list(spec.capabilities),
        fields=[item.as_dict() for item in spec.fields],
        sample=spec.sample_rows,
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return spec_from_row(row)


async def update_custom_format(session: AsyncSession, format_id: str,
                               payload: dict[str, Any]) -> FormatSpec:
    row = await get_custom_format(session, format_id)
    if row is None:
        raise KeyError(format_id)
    spec = parse_format_payload(payload, format_id=format_id)
    row.title = spec.title
    row.description = spec.description
    row.target = spec.target
    row.capabilities = list(spec.capabilities)
    row.fields = [item.as_dict() for item in spec.fields]
    row.sample = spec.sample_rows
    await session.commit()
    await session.refresh(row)
    return spec_from_row(row)


async def delete_custom_format(session: AsyncSession, format_id: str) -> None:
    row = await get_custom_format(session, format_id)
    if row is None:
        raise KeyError(format_id)
    await session.delete(row)
    await session.commit()
