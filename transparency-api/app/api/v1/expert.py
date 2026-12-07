"""Эндпоинты экспертной системы: вердикт, сигналы, контракты, процедуры, НПА."""
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.models.entity import Entity, Relation
from app.models.tender import Bid, Tender
from app.schemas.expert import (
    BidOut,
    ContractRow,
    FactOut,
    LawOut,
    SignalOut,
    TenderDetailOut,
    TenderOut,
    VerdictOut,
)
from app.services.contracts import contract_flags, flags_severity
from app.services.expert import LAWS, LEVEL_LABELS, all_signals, analyze_entity
from app.services.tenders import (
    colluding_pairs,
    group_bids,
    tender_flags,
    tender_severity,
)

router = APIRouter(prefix="/api/v1", tags=["expert"])


@router.get("/entities/{entity_id}/verdict", response_model=VerdictOut)
async def verdict(entity_id: int, session: AsyncSession = Depends(get_session)):
    entity = (
        await session.execute(select(Entity).where(Entity.id == entity_id))
    ).scalar_one_or_none()
    if entity is None:
        raise HTTPException(status_code=404, detail="Entity not found")
    v = await analyze_entity(session, entity)
    return VerdictOut(
        entity_id=entity.id,
        level=v.level,
        level_label=LEVEL_LABELS[v.level],
        summary=v.summary,
        recommendation=v.recommendation,
        facts=[FactOut(name=f.name, value=f.value) for f in v.facts],
        indicators=v.indicators,
        signals=[SignalOut(entity_id=entity.id, entity_name=entity.name, **s.__dict__)
                 for s in v.signals],
        laws=v.laws,
    )


@router.get("/signals", response_model=list[SignalOut])
async def signals_feed(
    response: Response,
    severity: str | None = None,
    rule: str | None = None,
    entity_id: int | None = None,
    q: str | None = None,
    limit: int = 500,
    offset: int = 0,
    session: AsyncSession = Depends(get_session),
):
    feed = await all_signals(session)
    if severity:
        feed = [s for s in feed if s["severity"] == severity]
    if rule:
        feed = [s for s in feed if s["rule"].lower() == rule.lower()]
    if entity_id is not None:
        feed = [s for s in feed if s["entity_id"] == entity_id]
    if q:
        needle = q.strip().lower()
        feed = [s for s in feed if needle in s["entity_name"].lower()
                or needle in s["description"].lower()
                or needle in s["scheme"].lower()]
    response.headers["X-Total-Count"] = str(len(feed))
    return feed[offset:offset + min(limit, 1000)]


@router.get("/contracts", response_model=list[ContractRow])
async def contracts(
    response: Response,
    severity: str | None = None,
    customer_id: int | None = None,
    supplier_id: int | None = None,
    q: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    amount_min: float | None = None,
    amount_max: float | None = None,
    sort: str = "amount_desc",
    limit: int = 200,
    offset: int = 0,
    session: AsyncSession = Depends(get_session),
):
    """Реестр контрактов: риск сторон и проверка самого контракта — раздельно."""
    relations = (await session.execute(select(Relation))).scalars().all()
    entities = {e.id: e for e in (await session.execute(select(Entity))).scalars().all()}
    feed = await all_signals(session)
    sev_of: dict[int, str] = {}
    for sig in feed:
        cur = sev_of.get(sig["entity_id"], "none")
        if sig["severity"] == "high" or cur == "high":
            sev_of[sig["entity_id"]] = "high"
        elif sig["severity"] == "medium":
            sev_of[sig["entity_id"]] = "medium"

    by_customer: dict[int, list[Relation]] = {}
    by_supplier: dict[int, int] = {}
    for relation in relations:
        by_customer.setdefault(relation.source_id, []).append(relation)
        by_supplier[relation.target_id] = by_supplier.get(relation.target_id, 0) + 1

    def side_severity(relation: Relation) -> str:
        levels = [sev_of.get(relation.source_id, "none"), sev_of.get(relation.target_id, "none")]
        return "high" if "high" in levels else "medium" if "medium" in levels else "none"

    status = {"high": "высокая_степень", "medium": "средняя_степень", "none": "в_норме"}
    rows: list[ContractRow] = []
    for relation in relations:
        attrs = relation.attributes or {}
        customer_rels = by_customer.get(relation.source_id, [])
        customer_avg = (
            sum(float((r.attributes or {}).get("amount", 0)) for r in customer_rels)
            / len(customer_rels) if customer_rels else 0.0
        )
        flags = contract_flags(
            relation, customer_avg, len(customer_rels),
            by_supplier.get(relation.target_id, 0),
        )
        contract_sev = flags_severity(flags)
        rows.append(ContractRow(
            id=relation.id,
            contract_number=attrs.get("contract_number", "—"),
            date=attrs.get("date", ""),
            amount=float(attrs.get("amount", 0)),
            subject=attrs.get("subject", ""),
            customer={"id": relation.source_id, "name": entities[relation.source_id].name},
            supplier={"id": relation.target_id, "name": entities[relation.target_id].name},
            source=attrs.get("data_source", ""),
            party_severity=side_severity(relation),
            contract_flags=flags,
            check_status=status[contract_sev],
            severity=contract_sev,
        ))

    if severity:
        rows = [r for r in rows if r.severity == severity]
    if customer_id is not None:
        rows = [r for r in rows if r.customer["id"] == customer_id]
    if supplier_id is not None:
        rows = [r for r in rows if r.supplier["id"] == supplier_id]
    if q:
        needle = q.strip().lower()
        rows = [r for r in rows if needle in r.contract_number.lower()
                or needle in r.subject.lower()
                or needle in r.customer["name"].lower()
                or needle in r.supplier["name"].lower()]
    if date_from:
        rows = [r for r in rows if r.date >= date_from]
    if date_to:
        rows = [r for r in rows if r.date <= date_to]
    if amount_min is not None:
        rows = [r for r in rows if r.amount >= amount_min]
    if amount_max is not None:
        rows = [r for r in rows if r.amount <= amount_max]

    if sort == "date_asc":
        rows.sort(key=lambda r: r.date)
    elif sort == "date_desc":
        rows.sort(key=lambda r: r.date, reverse=True)
    elif sort == "amount_asc":
        rows.sort(key=lambda r: r.amount)
    elif sort == "check":
        rank = {"high": 0, "medium": 1, "none": 2}
        rows.sort(key=lambda r: rank.get(r.severity, 3))
    else:
        rows.sort(key=lambda r: r.amount, reverse=True)

    response.headers["X-Total-Count"] = str(len(rows))
    return rows[offset:offset + min(limit, 1000)]


@router.get("/laws", response_model=list[LawOut])
async def laws():
    """Нормативно-правовая база, на которую ссылается экспертная система."""
    return LAWS


def _tender_payload(tender, bids, entities, pairs) -> dict:
    ordered = sorted(bids, key=lambda b: b.price)
    flags = tender_flags(tender, ordered, pairs)
    winner_bid = next((b for b in ordered if b.is_winner), None)
    winner = (
        {"id": winner_bid.supplier_id, "name": entities[winner_bid.supplier_id].name}
        if winner_bid else None
    )
    return {
        "id": tender.id,
        "subject": tender.subject,
        "procedure": tender.procedure,
        "date": tender.date,
        "submission_days": tender.submission_days,
        "start_price": tender.start_price,
        "customer": {"id": tender.customer_id, "name": entities[tender.customer_id].name},
        "bids_count": len(ordered),
        "winner": winner,
        "flags": flags,
        "severity": tender_severity(flags),
    }


async def _tender_context(session: AsyncSession):
    tenders = (await session.execute(select(Tender).order_by(Tender.date.desc()))).scalars().all()
    bids = (await session.execute(select(Bid))).scalars().all()
    entities = {en.id: en for en in (await session.execute(select(Entity))).scalars().all()}
    by_tender = group_bids(bids)
    pairs = colluding_pairs(tenders, by_tender)
    return tenders, bids, entities, by_tender, pairs


@router.get("/tenders", response_model=list[TenderOut])
async def tenders_list(
    response: Response,
    severity: str | None = None,
    flag: str | None = None,
    customer_id: int | None = None,
    q: str | None = None,
    sort: str = "date_desc",
    limit: int = 200,
    offset: int = 0,
    session: AsyncSession = Depends(get_session),
):
    """Процедурный слой: тендеры с заявками и индикаторами C1–C4."""
    tenders, _, entities, by_tender, pairs = await _tender_context(session)
    rows = [_tender_payload(t, by_tender.get(t.id, []), entities, pairs) for t in tenders]

    if severity:
        rows = [r for r in rows if r["severity"] == severity]
    if flag:
        needle = flag.upper()
        rows = [r for r in rows if any(f.startswith(needle) for f in r["flags"])]
    if customer_id is not None:
        rows = [r for r in rows if r["customer"]["id"] == customer_id]
    if q:
        needle = q.strip().lower()
        rows = [r for r in rows if needle in r["subject"].lower()
                or needle in r["procedure"].lower()
                or needle in r["customer"]["name"].lower()]

    if sort == "date_asc":
        rows.sort(key=lambda r: r["date"])
    elif sort == "price_desc":
        rows.sort(key=lambda r: r["start_price"], reverse=True)
    elif sort == "price_asc":
        rows.sort(key=lambda r: r["start_price"])
    else:
        rows.sort(key=lambda r: r["date"], reverse=True)

    response.headers["X-Total-Count"] = str(len(rows))
    return rows[offset:offset + min(limit, 1000)]


@router.get("/tenders/{tender_id}", response_model=TenderDetailOut)
async def tender_detail(tender_id: int, session: AsyncSession = Depends(get_session)):
    tenders, _, entities, by_tender, pairs = await _tender_context(session)
    tender = next((t for t in tenders if t.id == tender_id), None)
    if tender is None:
        raise HTTPException(status_code=404, detail="Tender not found")
    payload = _tender_payload(tender, by_tender.get(tender.id, []), entities, pairs)
    payload["bids"] = [
        BidOut(
            id=b.id,
            supplier={"id": b.supplier_id, "name": entities[b.supplier_id].name},
            price=b.price,
            is_winner=b.is_winner,
            admitted=(b.attributes or {}).get("admitted", True),
        )
        for b in sorted(by_tender.get(tender.id, []), key=lambda b: b.price)
    ]
    return payload
