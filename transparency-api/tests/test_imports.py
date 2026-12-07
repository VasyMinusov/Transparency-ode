"""Импорт реестров: каталог форматов, предпросмотр, загрузка и история."""
import json

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.core.db import async_session
from app.main import app
from app.models.entity import Entity, Relation
from app.models.import_batch import ImportBatch

CSV_CONTRACTS = (
    "ИНН заказчика;Заказчик;ИНН поставщика;Поставщик;Сумма;Дата\n"
    "9999000001;ООО «Импорт-Заказчик»;9999000002;ООО «Импорт-Поставщик»;"
    "1 250 000,50;15.03.2025\n"
)

INNS = ("9999000001", "9999000002")


async def _cleanup_entities(names: tuple[str, ...]) -> None:
    async with async_session() as session:
        ids = (await session.execute(
            select(Entity.id).where(Entity.name.in_(names))
        )).scalars().all()
        if ids:
            await session.execute(
                delete(Relation).where(
                    (Relation.source_id.in_(ids)) | (Relation.target_id.in_(ids))
                )
            )
            await session.execute(delete(Entity).where(Entity.id.in_(ids)))
        await session.commit()


def _api():
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def _file(name: str = "contracts.csv", content: bytes = CSV_CONTRACTS.encode("utf-8")):
    return {"file": (name, content, "text/csv")}


@pytest.mark.asyncio
async def test_formats_catalog_and_template():
    async with _api() as client:
        catalog = (await client.get("/api/v1/imports/formats")).json()
        template = await client.get("/api/v1/imports/formats/contracts/template")
        json_template = await client.get(
            "/api/v1/imports/formats/contracts/template", params={"fmt": "json"}
        )
        missing = await client.get("/api/v1/imports/formats/nope/template")
    ids = {item["id"] for item in catalog["formats"]}
    assert {"contracts", "tenders", "bids", "declarations", "relations"} <= ids
    contracts = next(item for item in catalog["formats"] if item["id"] == "contracts")
    assert {"customer_inn", "supplier_name", "amount"} <= {
        field["key"] for field in contracts["fields"]
    }
    assert template.status_code == 200
    assert "customer_inn" in template.text
    assert template.headers["content-disposition"].endswith('contracts_template.csv"')
    assert json.loads(json_template.text)[0]["customer_inn"]
    assert missing.status_code == 404


@pytest.mark.asyncio
async def test_preview_detects_russian_columns_and_normalizes_values():
    async with _api() as client:
        response = await client.post(
            "/api/v1/imports/preview",
            data={"format_id": "contracts"},
            files=_file(),
        )
    payload = response.json()
    assert response.status_code == 200, payload
    assert payload["mapping"]["customer_inn"] == "ИНН заказчика"
    assert payload["mapping"]["amount"] == "Сумма"
    assert payload["can_import"] is True
    assert payload["row_count"] == 1 and payload["valid_rows"] == 1
    assert payload["preview"][0]["date"] == "2025-03-15"
    assert payload["preview"][0]["amount"] == "1250000.5"


@pytest.mark.asyncio
async def test_preview_reports_invalid_rows_without_writing():
    bad = CSV_CONTRACTS + (
        "9999000003;ООО «Плохая сумма»;9999000004;ООО «Поставщик 2»;abc;31.31.2025\n"
    )
    async with _api() as client:
        response = await client.post(
            "/api/v1/imports/preview",
            data={"format_id": "contracts"},
            files=_file(content=bad.encode("utf-8")),
        )
    payload = response.json()
    assert payload["row_count"] == 2
    assert payload["valid_rows"] == 1
    assert payload["invalid_rows"] == 1
    assert any(issue["severity"] == "error" for issue in payload["issues"])


@pytest.mark.asyncio
async def test_preview_rejects_unmapped_required_field():
    async with _api() as client:
        response = await client.post(
            "/api/v1/imports/preview",
            data={"format_id": "contracts"},
            files=_file(content=b"A;B\n1;2\n"),
        )
    payload = response.json()
    assert response.status_code == 200, payload
    assert payload["missing_required"]
    assert payload["can_import"] is False


@pytest.mark.asyncio
async def test_commit_imports_contract_and_writes_history():
    batch_id = None
    try:
        async with _api() as client:
            response = await client.post(
                "/api/v1/imports/commit",
                data={"format_id": "contracts"},
                files=_file(name="test_registry.csv"),
            )
            assert response.status_code == 200, response.text
            payload = response.json()
            batch_id = payload["id"]
            assert payload["rows_imported"] == 1
            assert payload["relations_created"] == 1
            assert payload["entities_created"] == 2

            history = (await client.get("/api/v1/imports/history")).json()
            assert any(row["id"] == batch_id for row in history)

            contracts = (await client.get("/api/v1/contracts", params={"limit": 1000})).json()
            imported = next(row for row in contracts if row["source"] == "import:test_registry.csv")
            assert imported["amount"] == 1250000.5
    finally:
        async with async_session() as session:
            ids = (await session.execute(
                select(Entity.id).where(Entity.external_id.in_(INNS))
            )).scalars().all()
            if ids:
                await session.execute(
                    delete(Relation).where(
                        (Relation.source_id.in_(ids)) | (Relation.target_id.in_(ids))
                    )
                )
                await session.execute(delete(Entity).where(Entity.id.in_(ids)))
            if batch_id is not None:
                await session.execute(delete(ImportBatch).where(ImportBatch.id == batch_id))
            await session.commit()


@pytest.mark.asyncio
async def test_commit_rejects_missing_required_mapping():
    async with _api() as client:
        response = await client.post(
            "/api/v1/imports/commit",
            data={"format_id": "contracts"},
            files=_file(content=b"A;B\n1;2\n"),
        )
    assert response.status_code == 422


SCHEMA = {
    "id": "tech_contracts",
    "title": "Технический реестр связей",
    "description": "Проверка JSON-схемы и обработки",
    "target": "relations",
    "capabilities": ["relations"],
    "fields": [
        {"key": "source_name", "label": "Источник", "type": "text", "required": True},
        {"key": "target_name", "label": "Цель", "type": "text", "required": True},
        {"key": "relation_type", "label": "Связь", "type": "text", "required": True},
        {"key": "amount", "label": "Сумма", "type": "number", "required": False},
    ],
    "sample": [{"source_name": "А", "target_name": "Б",
                "relation_type": "связан_с", "amount": "10"}],
}


@pytest.mark.asyncio
async def test_custom_format_crud_and_validation():
    async with _api() as client:
        invalid = await client.post("/api/v1/imports/formats", json={
            "id": "Bad ID", "title": "", "target": "unknown",
            "fields": [{"key": "a", "label": "", "type": "wat"}],
        })
        created = await client.post("/api/v1/imports/formats", json=SCHEMA)
        duplicate = await client.post("/api/v1/imports/formats", json=SCHEMA)
        catalog = (await client.get("/api/v1/imports/formats")).json()["formats"]
        custom = next(item for item in catalog if item["id"] == "tech_contracts")
        updated = await client.put("/api/v1/imports/formats/tech_contracts", json={
            **SCHEMA, "title": "Обновлённый реестр",
        })
        deleted = await client.delete("/api/v1/imports/formats/tech_contracts")
        after = (await client.get("/api/v1/imports/formats")).json()["formats"]

    assert invalid.status_code == 422
    assert created.status_code == 201, created.text
    assert duplicate.status_code == 422
    assert custom["builtin"] is False
    assert custom["origin"] == "custom"
    assert updated.json()["title"] == "Обновлённый реестр"
    assert deleted.status_code == 204
    assert all(item["id"] != "tech_contracts" for item in after)


@pytest.mark.asyncio
async def test_json_preview_and_commit_without_file():
    names = ("ООО «JSON-А»", "ООО «JSON-Б»")
    try:
        async with _api() as client:
            await client.post("/api/v1/imports/formats", json=SCHEMA)
            preview = await client.post("/api/v1/imports/json/preview", json={
                "format_id": "tech_contracts",
                "rows": [{"source_name": names[0], "target_name": names[1],
                          "relation_type": "связан_с", "amount": "15"}],
            })
            commit = await client.post("/api/v1/imports/json/commit", json={
                "format_id": "tech_contracts",
                "data": [{"source_name": names[0], "target_name": names[1],
                          "relation_type": "связан_с", "amount": "15"}],
            })
            await client.delete("/api/v1/imports/formats/tech_contracts")
    finally:
        await _cleanup_entities(names)

    payload = preview.json()
    assert preview.status_code == 200, payload
    assert payload["source"] == "json"
    assert payload["valid_rows"] == 1
    assert payload["can_import"] is True
    assert commit.status_code == 200, commit.text
    assert commit.json()["rows_imported"] == 1
    assert commit.json()["relations_created"] == 1


@pytest.mark.asyncio
async def test_history_delete_removes_batch_only():
    names = ("ООО «История-А»", "ООО «История-Б»")
    try:
        async with _api() as client:
            created = await client.post("/api/v1/imports/json/commit", json={
                "format_id": "relations",
                "rows": [{"source_name": names[0],
                          "target_name": names[1],
                          "relation_type": "связан_с"}],
            })
            batch_id = created.json()["id"]
            deleted = await client.delete(f"/api/v1/imports/history/{batch_id}")
            missing = await client.delete(f"/api/v1/imports/history/{batch_id}")
    finally:
        await _cleanup_entities(names)

    assert created.status_code == 200, created.text
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] == batch_id
    assert missing.status_code == 404
