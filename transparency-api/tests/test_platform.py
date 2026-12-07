"""P2: роли, ETag и лимит запросов."""
import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import settings
from app.main import app


def _api():
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


@pytest.fixture
def roles(monkeypatch):
    monkeypatch.setattr(settings, "api_admin_token", "admin-token")
    monkeypatch.setattr(settings, "api_senior_token", "senior-token")
    monkeypatch.setattr(settings, "api_specialist_token", "specialist-token")


@pytest.mark.asyncio
async def test_roles_protect_mutations(roles):
    async with _api() as client:
        entities = (await client.get("/api/v1/entities", params={"limit": 1})).json()
        payload = {"entity_id": entities[0]["id"], "status": "in_review",
                   "signal_key": "R9:1:roles", "rule": "R9"}

        anonymous = await client.post("/api/v1/decisions", json=payload)
        specialist = await client.post("/api/v1/decisions", json=payload,
                                       headers={"X-API-Token": "specialist-token"})
        senior = await client.post("/api/v1/decisions", json=payload,
                                   headers={"X-API-Token": "senior-token"})
        settings_as_senior = await client.post(
            "/api/v1/settings/llm",
            headers={"X-API-Token": "senior-token"},
            json={"provider": "offline"},
        )
        settings_as_admin = await client.post(
            "/api/v1/settings/llm",
            headers={"X-API-Token": "admin-token"},
            json={"provider": "offline"},
        )

    assert anonymous.status_code == 401
    assert specialist.status_code == 201
    assert senior.status_code == 201
    assert settings_as_senior.status_code == 403
    assert settings_as_admin.status_code == 200


@pytest.mark.asyncio
async def test_import_requires_senior_and_format_requires_admin(roles):
    async with _api() as client:
        preview = {"format_id": "relations", "rows": [{
            "source_name": "A", "target_name": "B", "relation_type": "связан_с",
        }]}
        specialist = await client.post(
            "/api/v1/imports/json/preview", json=preview,
            headers={"X-API-Token": "specialist-token"},
        )
        senior = await client.post(
            "/api/v1/imports/json/preview", json=preview,
            headers={"X-API-Token": "senior-token"},
        )
        schema = {"id": "custom_x", "title": "X", "target": "relations",
                  "fields": [{"key": "a", "label": "A", "type": "text"}]}
        format_as_senior = await client.post(
            "/api/v1/imports/formats", json=schema,
            headers={"X-API-Token": "senior-token"},
        )
        format_as_admin = await client.post(
            "/api/v1/imports/formats", json=schema,
            headers={"X-API-Token": "admin-token"},
        )
        # Убираем тестовый формат, чтобы не влиять на другие проверки.
        if format_as_admin.status_code == 201:
            await client.delete("/api/v1/imports/formats/custom_x",
                                headers={"X-API-Token": "admin-token"})

    assert specialist.status_code == 403
    assert senior.status_code == 200
    assert format_as_senior.status_code == 403
    assert format_as_admin.status_code == 201


@pytest.mark.asyncio
async def test_auth_me_reports_three_roles(roles):
    async with _api() as client:
        anonymous = await client.get("/api/v1/auth/me")
        specialist = await client.get("/api/v1/auth/me",
                                      headers={"X-API-Token": "specialist-token"})
        senior = await client.get("/api/v1/auth/me",
                                  headers={"X-API-Token": "senior-token"})
        admin = await client.get("/api/v1/auth/me",
                                 headers={"X-API-Token": "admin-token"})
        roles_catalog = await client.get("/api/v1/auth/roles")

    assert anonymous.status_code == 401 or anonymous.json()["role"] is None
    assert specialist.json()["role"] == "specialist"
    assert senior.json()["role"] == "senior-specialist"
    assert admin.json()["role"] == "admin"
    assert [item["id"] for item in roles_catalog.json()["roles"]] == [
        "specialist", "senior-specialist", "admin",
    ]


@pytest.mark.asyncio
async def test_audit_read_requires_admin(roles):
    async with _api() as client:
        specialist = await client.get("/api/v1/audit",
                                      headers={"X-API-Token": "specialist-token"})
        senior = await client.get("/api/v1/audit",
                                  headers={"X-API-Token": "senior-token"})
        admin = await client.get("/api/v1/audit",
                                 headers={"X-API-Token": "admin-token"})

    assert specialist.status_code == 403
    assert senior.status_code == 403
    assert admin.status_code == 200


@pytest.mark.asyncio
async def test_etag_and_not_modified(monkeypatch):
    async with _api() as client:
        first = await client.get("/api/v1/graph")
        etag = first.headers.get("ETag")
        second = await client.get("/api/v1/graph",
                                  headers={"If-None-Match": etag or ""})
    assert etag
    assert first.status_code == 200
    assert second.status_code == 304
    assert second.content == b""


@pytest.mark.asyncio
async def test_rate_limit_on_expensive_routes(monkeypatch):
    from app import main

    monkeypatch.setattr(settings, "rate_limit_per_minute", 2)
    main._rate_hits.clear()
    async with _api() as client:
        allowed = [await client.get("/api/v1/graph") for _ in range(2)]
        limited = await client.get("/api/v1/graph")
    main._rate_hits.clear()
    assert all(response.status_code == 200 for response in allowed)
    assert limited.status_code == 429
    assert limited.headers.get("Retry-After")
