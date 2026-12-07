"""P3-3: синтетические декларации и гипотезы расхождений."""
from types import SimpleNamespace

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, func, select

from app.adapters.declarations import DeclarationsAdapter
from app.core.db import async_session
from app.main import app
from app.models.declaration import Declaration
from app.services.declarations import findings
from app.services.seed import seed_declarations


def test_declarations_adapter_contract():
    adapter = DeclarationsAdapter()
    ok, detail = adapter.available()
    assert ok and "Синтетический" in detail
    assert {"income", "expenses", "property", "liabilities", "relatives"} <= adapter.capabilities
    rows = adapter.load_rows()
    assert len(rows) == 6
    assert {row["person_external_id"] for row in rows} == {
        "DECL-001", "DECL-002", "DECL-003", "DECL-004",
    }
    for row in rows:
        assert row["data_source"] == "declarations_mock"
        assert row["attributes"]["synthetic"] is True
        assert row["income_total"] > 0
    assert adapter.load() == []


def _decl(**overrides):
    base = {"income_total": 1_000_000, "expenses_total": 600_000,
            "property_value": 1_000_000, "liabilities_total": 100_000}
    base.update(overrides)
    return SimpleNamespace(**base)


def test_findings_d1_d2_d3():
    row = _decl(expenses_total=2_400_000, property_value=6_000_000,
                liabilities_total=3_000_000)
    codes = {finding["code"] for finding in findings(row)}
    assert codes == {"D1", "D2", "D3"}
    high = {finding["code"] for finding in findings(row) if finding["severity"] == "high"}
    assert high == {"D1", "D2"}
    for finding in findings(row):
        assert finding["law_refs"] == ["fz-273"]
        assert "гипотеза" not in finding["description"].lower()


def test_findings_are_clean_for_consistent_declaration():
    assert findings(_decl()) == []


def test_findings_skip_zero_income():
    assert findings(_decl(income_total=0)) == []


@pytest.mark.asyncio
async def test_declarations_api_returns_seeded_rows_with_findings():
    async with async_session() as session:
        result = await seed_declarations(session, DeclarationsAdapter())
        assert result["declarations_created"] == 6
        again = await seed_declarations(session, DeclarationsAdapter())
        assert again["declarations_created"] == 0
        total = (await session.execute(select(func.count(Declaration.id)))).scalar_one()
        assert total == 6

    try:
        async with AsyncClient(transport=ASGITransport(app=app),
                               base_url="http://test") as client:
            rows = (await client.get("/api/v1/declarations")).json()
            years = (await client.get("/api/v1/declarations/years")).json()
            filtered = (await client.get("/api/v1/declarations",
                                         params={"q": "Сидоров"})).json()
            detail = (await client.get(f"/api/v1/declarations/{rows[0]['id']}")).json()
        assert len(rows) == 6
        assert rows[0]["data_source"] == "declarations_mock"
        assert rows[0]["attributes"]["synthetic"] is True
        assert any(row["findings"] for row in rows)
        assert {item["year"] for item in years["years"]} == {2022, 2023}
        assert len(filtered) == 1
        assert detail["id"] == rows[0]["id"]
    finally:
        async with async_session() as session:
            await session.execute(delete(Declaration))
            await session.commit()


@pytest.mark.asyncio
async def test_declaration_404():
    async with AsyncClient(transport=ASGITransport(app=app),
                           base_url="http://test") as client:
        response = await client.get("/api/v1/declarations/999999")
    assert response.status_code == 404
