"""P2: аудит изменений и request-id."""
import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


def _api():
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


@pytest.mark.asyncio
async def test_decision_writes_audit_event_with_actor():
    async with _api() as client:
        entities = (await client.get("/api/v1/entities", params={"limit": 1})).json()
        entity_id = entities[0]["id"]
        created = await client.post(
            "/api/v1/decisions",
            headers={"X-Actor": "analyst-ivanov"},
            json={"entity_id": entity_id, "signal_key": "R1:1:abc",
                  "rule": "R1", "status": "confirmed", "comment": "проверено"},
        )
        assert created.status_code == 201
        audit = (await client.get("/api/v1/audit",
                                  params={"action": "decision.create"})).json()
    assert audit
    event = audit[0]
    assert event["actor"] == "analyst-ivanov"
    assert event["object_type"] == "decision"
    assert event["payload"]["signal_key"] == "R1:1:abc"
    assert event["payload"]["status"] == "confirmed"


@pytest.mark.asyncio
async def test_load_and_audit_filters():
    async with _api() as client:
        loaded = await client.post("/api/v1/load", headers={"X-Actor": "admin"})
        assert loaded.status_code == 200
        filtered = await client.get("/api/v1/audit", params={"actor": "admin"})
        total = filtered.headers["X-Total-Count"]
    assert int(total) >= 1
    assert all(row["actor"] == "admin" for row in filtered.json())


@pytest.mark.asyncio
async def test_request_id_header_and_readiness():
    async with _api() as client:
        response = await client.get("/api/v1/meta")
        ready = await client.get("/health/ready")
    assert response.headers["X-Request-ID"]
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"


@pytest.mark.asyncio
async def test_api_token_protects_mutations(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "api_admin_token", "secret-token")
    async with _api() as client:
        entities = (await client.get("/api/v1/entities", params={"limit": 1})).json()
        payload = {"entity_id": entities[0]["id"], "status": "in_review",
                   "signal_key": "R2:1:abc", "rule": "R2"}
        denied = await client.post("/api/v1/decisions", json=payload)
        allowed = await client.post("/api/v1/decisions", json=payload,
                                    headers={"X-API-Token": "secret-token"})
        read_ok = await client.get("/api/v1/signals", params={"limit": 1})
    assert denied.status_code == 401
    assert allowed.status_code == 201
    assert read_ok.status_code == 200
