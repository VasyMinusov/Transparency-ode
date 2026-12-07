"""P0: доверие к данным — НПА, оценки, поиск, C4, метаданные, провайдеры."""
import json
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.services.expert import LAWS

CORPUS = Path(__file__).resolve().parents[1] / "data" / "legal_corpus.json"


def _api():
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


@pytest.mark.asyncio
async def test_all_law_refs_exist_in_laws_and_corpus():
    laws = {law["id"]: law for law in LAWS}
    corpus = json.loads(CORPUS.read_text(encoding="utf-8"))
    ids = [entry["id"] for entry in corpus]
    assert len(ids) == len(set(ids)), "идентификаторы корпуса должны быть уникальны"

    prefix = {"fz-44": "fz44-", "fz-273": "fz273-", "fz-115": "fz115-",
              "fz-79": "fz79-"}

    async with _api() as client:
        feed = (await client.get("/api/v1/signals")).json()
    refs = {ref for signal in feed for ref in signal["law_refs"]}
    assert refs, "у сигналов должны быть правовые основания"
    assert refs <= set(laws), f"неизвестные law_ref: {refs - set(laws)}"
    for ref in refs:
        if ref in prefix:
            assert any(entry_id.startswith(prefix[ref]) for entry_id in ids), \
                f"для {ref} нет статей в корпусе"
        else:
            assert ref in ids, f"для {ref} нет записи в корпусе"


@pytest.mark.asyncio
async def test_search_by_inn_and_case_insensitive_name():
    async with _api() as client:
        entities = (await client.get("/api/v1/entities")).json()
        with_inn = next(e for e in entities if e["external_id"] and len(e["external_id"]) >= 6)
        inn = with_inn["external_id"]

        by_inn = await client.get("/api/v1/entities", params={"q": inn[:6]})
        by_name = await client.get("/api/v1/entities",
                                   params={"q": with_inn["name"][:5].lower()})
    assert any(e["id"] == with_inn["id"] for e in by_inn.json())
    assert any(e["id"] == with_inn["id"] for e in by_name.json())


@pytest.mark.asyncio
async def test_graph_report_and_risk_scores_are_equal():
    async with _api() as client:
        graph = (await client.get("/api/v1/graph")).json()
        graph_scores = {n["id"]: n["risk_score"] for n in graph["nodes"]}
        for node in graph["nodes"][:3]:
            report = (await client.get(f"/api/v1/entities/{node['id']}/report")).json()
            risk = (await client.get(f"/api/v1/entities/{node['id']}/risk")).json()
            assert report["risk_score"] == graph_scores[node["id"]]
            assert risk["risk_score"] == graph_scores[node["id"]]


@pytest.mark.asyncio
async def test_tenders_expose_c1_c4_and_detail():
    async with _api() as client:
        rows = (await client.get("/api/v1/tenders", params={"limit": 1000})).json()
        codes = {flag.split(":")[0] for row in rows for flag in row["flags"]}
        assert {"C1", "C2", "C3", "C4"} <= codes, f"в API не видны все процедурные флаги: {codes}"
        only_c4 = (await client.get("/api/v1/tenders", params={"flag": "C4"})).json()
        assert only_c4 and all(any(f.startswith("C4") for f in row["flags"]) for row in only_c4)

        detail = (await client.get(f"/api/v1/tenders/{rows[0]['id']}")).json()
        assert detail["bids"] and detail["id"] == rows[0]["id"]
        assert all("admitted" in bid for bid in detail["bids"])


@pytest.mark.asyncio
async def test_contract_has_party_severity_and_contract_flags():
    async with _api() as client:
        rows = (await client.get("/api/v1/contracts", params={"limit": 1000})).json()
    assert rows
    first = rows[0]
    assert isinstance(first["id"], int)
    assert first["party_severity"] in ("none", "medium", "high")
    assert isinstance(first["contract_flags"], list)
    assert all({"code", "label", "severity"} <= set(flag) for flag in first["contract_flags"])
    k1 = [row for row in rows if any(f["code"] == "K1" for f in row["contract_flags"])]
    assert k1, "в синтетике есть контракты с авансом выше 50%"


@pytest.mark.asyncio
async def test_meta_matches_database_and_providers():
    async with _api() as client:
        meta = (await client.get("/api/v1/meta")).json()
        settings = (await client.get("/api/v1/settings/llm")).json()
    assert meta["app_version"] == "0.8.0"
    assert meta["dataset"] == "synthetic"
    assert meta["counts"] == {"entities": 44, "relations": 94, "tenders": 44, "bids": 112}
    assert meta["legal_corpus"] == {"articles": 27, "acts": 6}
    assert meta["data_version"] >= 0
    assert meta["model"]["name"] == "xgb-risk"
    assert meta["model"]["version"].startswith("xgb-risk-synth-")
    assert 0.5 <= meta["model"]["metrics"]["roc_auc"] <= 1.0
    assert meta["model"]["features"]
    assert all(source["enabled"] for source in meta["sources"]
               if source["id"] in ("procurement_mock", "tenders_mock"))
    provider_ids = {p["id"] for p in settings["providers"]}
    assert provider_ids == {"offline", "ollama"}
    assert settings["provider"] in provider_ids
    assert meta["providers"]["legal"] == "local-corpus"


@pytest.mark.asyncio
async def test_two_signals_of_one_entity_get_separate_decisions():
    async with _api() as client:
        feed = (await client.get("/api/v1/signals")).json()
        by_entity: dict[int, list] = {}
        for signal in feed:
            by_entity.setdefault(signal["entity_id"], []).append(signal)
        entity_id, signals = next(
            (eid, items) for eid, items in by_entity.items()
            if len({s["signal_key"] for s in items}) >= 2
        )
        assert all(s["signal_key"] for s in signals)

        a, b = signals[0], signals[1]
        created_a = await client.post("/api/v1/decisions", json={
            "entity_id": entity_id, "signal_key": a["signal_key"], "rule": a["rule"],
            "author": "аналитик", "status": "confirmed", "comment": "проверено",
        })
        created_b = await client.post("/api/v1/decisions", json={
            "entity_id": entity_id, "signal_key": b["signal_key"], "rule": b["rule"],
            "author": "аналитик", "status": "rejected", "comment": "ложное срабатывание",
        })
        assert created_a.status_code == created_b.status_code == 201
        assert created_a.json()["status"] == "confirmed"
        assert created_b.json()["status"] == "rejected"

        filtered = (await client.get("/api/v1/decisions",
                                     params={"signal_key": a["signal_key"]})).json()
    assert filtered and all(d["signal_key"] == a["signal_key"] for d in filtered)


@pytest.mark.asyncio
async def test_pagination_headers_and_filters():
    async with _api() as client:
        entities = await client.get("/api/v1/entities", params={"limit": 3})
        signals = await client.get("/api/v1/signals", params={"severity": "high", "limit": 2})
        contracts = await client.get("/api/v1/contracts", params={
            "severity": "high", "limit": 1,
        })
    assert entities.headers["X-Total-Count"] == "44"
    assert len(entities.json()) == 3
    assert all(s["severity"] == "high" for s in signals.json())
    assert len(signals.json()) <= 2
    assert all(c["severity"] == "high" for c in contracts.json())


@pytest.mark.asyncio
async def test_legal_search_can_filter_by_act_and_group_articles():
    async with _api() as client:
        search = (await client.get("/api/v1/legal/search",
                                   params={"q": "взятка", "act": "УК РФ"})).json()
        acts = (await client.get("/api/v1/legal/acts")).json()
    assert search["results"] and all(r["act"] == "УК РФ" for r in search["results"])
    assert acts["grouped"]
    assert sum(len(act["articles"]) for act in acts["grouped"]) == 27
