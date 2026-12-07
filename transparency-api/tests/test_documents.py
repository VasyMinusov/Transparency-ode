"""P3-1: локальное извлечение фактов и очередь проверки документов."""
from io import BytesIO

import pytest
from docx import Document as Docx
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.core.db import async_session
from app.main import app
from app.models.document import Document
from app.models.entity import Entity
from app.services.documents.local import extract_facts, extract_text

SAMPLES = [
    ("ООО «Альфа-Тест» ИНН 7701000001, контракт № A-1 от 01.02.2024 на 100 000 руб.", "organization"),
    ("АО «Бета-Тест» ИНН 7701000002, договор № B-2 от 02.03.2024 на 200 000 руб.", "organization"),
    ("ПАО «Гамма-Тест» ИНН 7701000003, поставка на 300 000 руб.", "organization"),
    ("ГБУ «Дельта-Тест» ИНН 7701000004, контракт № D-4 от 04.05.2024.", "organization"),
    ("МУП «Эпсилон-Тест» ИНН 7701000005, оплата 500 000 руб.", "organization"),
    ("ООО «Дзета-Тест» ИНН 7701000006, договор № Z-6 от 06.07.2024.", "organization"),
    ("ГКУ «Эта-Тест» ИНН 7701000007, контракт № E-7 от 07.08.2024.", "organization"),
    ("ФГУП «Тета-Тест» ИНН 7701000008, сумма 800 000 руб.", "organization"),
    ("ООО «Йота-Тест» ИНН 7701000009, контракт № I-9 от 09.10.2024.", "organization"),
    ("АО «Каппа-Тест» ИНН 7701000010, договор № K-10 от 10.11.2024.", "organization"),
]


@pytest.mark.parametrize(("text", "kind"), SAMPLES)
def test_ten_documents_produce_entities(text: str, kind: str):
    facts = extract_facts(text)
    assert any(fact["type"] == kind for fact in facts)
    assert any(fact["type"] == "inn" for fact in facts)
    assert not any(fact["source"] != "local" for fact in facts)


def test_extracts_person_contract_amount_date():
    text = ("ФИО: Иванов Иван Иванович. ООО «Тест» ИНН 7701000011, "
            "контракт № 42/2024 от 15.03.2024 на 1 250 000 руб.")
    facts = extract_facts(text)
    values = {(fact["type"], fact["value"]) for fact in facts}
    assert ("organization", "ООО «Тест»") in values
    assert ("inn", "7701000011") in values
    assert ("person", "Иванов Иван Иванович") in values
    assert ("contract_number", "42/2024") in values
    assert ("date", "15.03.2024") in values
    assert any(kind == "amount" for kind, _ in values)


def test_extract_text_rejects_unknown_mime():
    with pytest.raises(ValueError):
        extract_text(b"data", "application/zip")


def _client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _cleanup(document_id: int, entity_ids: list[int]) -> None:
    async with async_session() as session:
        if entity_ids:
            await session.execute(delete(Entity).where(Entity.id.in_(entity_ids)))
        await session.execute(delete(Document).where(Document.id == document_id))
        await session.commit()


@pytest.mark.asyncio
async def test_upload_approve_and_entities_appear():
    content = ("ООО «Уникальный Тест-Док» ИНН 7799000012, "
               "контракт № U-1 от 20.04.2024 на 900 000 руб.").encode()
    async with _client() as client:
        upload = await client.post(
            "/api/v1/documents",
            files={"file": ("dogovor.txt", content, "text/plain")},
            headers={"X-Actor": "tester"},
        )
        assert upload.status_code == 201, upload.text
        doc = upload.json()
        assert doc["status"] == "pending"
        assert any(f["type"] == "organization" for f in doc["facts"])

        review = await client.post(
            f"/api/v1/documents/{doc['id']}/review",
            json={"status": "approved", "note": "проверено"},
            headers={"X-Actor": "tester"},
        )
        assert review.status_code == 200, review.text
        approved = review.json()
        assert approved["status"] == "approved"
        assert approved["entity_ids"]
        assert approved["reviewer"] == "tester"

        entities = (await client.get("/api/v1/entities",
                                     params={"q": "Уникальный Тест-Док"})).json()
    try:
        assert entities
        entity = entities[0]
        assert entity["attributes"]["data_source"] == "document_upload"
        assert entity["attributes"]["document_id"] == doc["id"]
    finally:
        await _cleanup(doc["id"], approved["entity_ids"])


@pytest.mark.asyncio
async def test_reject_creates_no_entities():
    content = "ООО «Отклонённый Тест-Док» ИНН 7799000013, сумма 1000 руб.".encode()
    async with _client() as client:
        doc = (await client.post(
            "/api/v1/documents",
            files={"file": ("reject.txt", content, "text/plain")},
        )).json()
        review = await client.post(
            f"/api/v1/documents/{doc['id']}/review",
            json={"status": "rejected", "note": "ложное срабатывание"},
        )
        assert review.status_code == 200
        assert review.json()["status"] == "rejected"
        assert review.json()["entity_ids"] == []
        second = await client.post(f"/api/v1/documents/{doc['id']}/review",
                                   json={"status": "approved"})
        assert second.status_code == 409
    await _cleanup(doc["id"], [])


@pytest.mark.asyncio
async def test_duplicate_and_unsupported_document():
    content = b"TXT unique duplicate check"
    async with _client() as client:
        first = await client.post(
            "/api/v1/documents",
            files={"file": ("dup.txt", content, "text/plain")},
        )
        assert first.status_code == 201
        duplicate = await client.post(
            "/api/v1/documents",
            files={"file": ("dup2.txt", content, "text/plain")},
        )
        assert duplicate.status_code == 409
        bad = await client.post(
            "/api/v1/documents",
            files={"file": ("bad.zip", b"PK", "application/zip")},
        )
        assert bad.status_code == 415
    await _cleanup(first.json()["id"], [])


@pytest.mark.asyncio
async def test_docx_upload_extracts_facts():
    buffer = BytesIO()
    docx = Docx()
    docx.add_paragraph("ООО «Документ-Тест» ИНН 7799000014, сумма 400 000 руб.")
    docx.save(buffer)
    content = buffer.getvalue()
    async with _client() as client:
        response = await client.post(
            "/api/v1/documents",
            files={"file": ("act.docx", content,
                            "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
        )
        assert response.status_code == 201, response.text
        body = response.json()
        assert any(f["type"] == "organization" for f in body["facts"])
        assert any(f["type"] == "inn" for f in body["facts"])
    await _cleanup(body["id"], [])


@pytest.mark.asyncio
async def test_document_list_and_extractors_status():
    async with _client() as client:
        listed = await client.get("/api/v1/documents")
        assert listed.status_code == 200
        assert isinstance(listed.json(), list)
        status = (await client.get("/api/v1/documents/extractors")).json()
    assert status["extractors"][0]["id"] == "local"
    assert status["extractors"][0]["enabled"] is True
    assert status["extractors"][0]["requires_network"] is False


@pytest.mark.asyncio
async def test_unknown_document_404():
    async with _client() as client:
        response = await client.get("/api/v1/documents/999999")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_document_rows_have_sha256():
    async with async_session() as session:
        rows = (await session.execute(select(Document))).scalars().all()
    assert all(len(row.sha256) == 64 for row in rows)
