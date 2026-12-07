"""Процедурный слой: флаги тендера C1–C4 в одном месте.

Эти же индикаторы использует экспертная система. Один расчёт — один источник
правды для API и правил, чтобы C4 не терялся между экранами.
"""
COMPETITIVE = {"открытый конкурс", "аукцион", "запрос котировок"}


def group_bids(bids: list) -> dict[int, list]:
    grouped: dict[int, list] = {}
    for bid in bids:
        grouped.setdefault(bid.tender_id, []).append(bid)
    return grouped


def colluding_pairs(tenders: list, by_tender: dict[int, list]) -> set[tuple[int, int]]:
    """Пары участников, которые вместе подают заявки, а побеждает всегда один."""
    stats: dict[tuple[int, int], dict] = {}
    for tender in tenders:
        bids = by_tender.get(tender.id, [])
        if len(bids) < 2:
            continue
        winner = next((b.supplier_id for b in bids if b.is_winner), None)
        if winner is None:
            continue
        for bid in bids:
            if bid.supplier_id == winner:
                continue
            key = tuple(sorted((bid.supplier_id, winner)))
            item = stats.setdefault(key, {"together": 0, "wins": {}})
            item["together"] += 1
            item["wins"][winner] = item["wins"].get(winner, 0) + 1
    return {
        pair for pair, item in stats.items()
        if item["together"] >= 3 and max(item["wins"].values()) == item["together"]
    }


def tender_flags(tender, bids: list, pairs: set[tuple[int, int]]) -> list[str]:
    ordered = sorted(bids, key=lambda b: b.price)
    flags: list[str] = []
    if tender.procedure in COMPETITIVE and len(ordered) == 1:
        flags.append("C1: единственный участник")
    if len(ordered) >= 2:
        close = any(
            abs(ordered[i].price - ordered[i + 1].price) / max(ordered[i].price, 1) < 0.005
            for i in range(len(ordered) - 1)
        )
        multiples = len(ordered) >= 3 and all(b.price % 1000 == 0 for b in ordered)
        if close or multiples:
            flags.append("C2: идентичные/кратные цены")
    if len(ordered) >= 3:
        admitted = [b for b in ordered if (b.attributes or {}).get("admitted", True)]
        if len(admitted) == 1 and admitted[0].is_winner:
            flags.append("C4: отсечение конкурентов")
    winner_bid = next((b for b in ordered if b.is_winner), None)
    if winner_bid and len(ordered) >= 2:
        for bid in ordered:
            if bid.supplier_id == winner_bid.supplier_id:
                continue
            if tuple(sorted((bid.supplier_id, winner_bid.supplier_id))) in pairs:
                flags.append("C3: пара с постоянным победителем")
                break
    return flags


def tender_severity(flags: list[str]) -> str:
    if any(flag.startswith("C3") for flag in flags):
        return "high"
    return "medium" if flags else "none"
