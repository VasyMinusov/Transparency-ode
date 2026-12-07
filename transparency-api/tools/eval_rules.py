"""Оценка качества правил экспертной системы (precision/recall).

Генерирует детерминированный набор размеченных синтетических кейсов:
позитивные (схема заложена конструктором) и негативные (контрольные).
Считает TP/FP/FN по каждому правилу через тот же движок, что и продакшен.

Запуск: uv run python tools/eval_rules.py
Результат: печать таблицы + запись в data/eval_report.json (для паспорта).
"""
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # корень transparency-api

from app.models.entity import Entity, Relation
from app.models.tender import Bid, Tender
from app.services.expert import _analyze_rules

rng = random.Random(42)


def ent(eid: str, name: str, **attrs) -> Entity:
    return Entity(id=int(eid), name=name, entity_type="org",
                  external_id=eid, attributes=attrs)


def rel(rid: str, src: Entity, tgt: Entity, amount: float, date: str,
        data_source: str = "eval_synthetic", **extra) -> Relation:
    attrs = {"amount": amount, "date": date, "data_source": data_source, **extra}
    return Relation(id=int(rid), source_id=src.id, target_id=tgt.id,
                    relation_type="заключен_контракт", weight=amount / 1e6,
                    attributes=attrs)


CASES = []  # (название, правило, factory) — factory строит (entities, relations, tenders, bids, target)


def case(name, rule):
    def deco(fn):
        CASES.append((name, rule, fn))
        return fn
    return deco


# ── Позитивные кейсы ──
@case("концентрация у одного поставщика", "R1")
def _():
    cust, sup, other = ent("1", "Заказчик"), ent("2", "Поставщик"), ent("3", "Другой")
    rels = [rel(str(100 + i), cust, sup, 1_000_000, f"2024-{i + 1:02d}-10") for i in range(6)]
    rels.append(rel("199", cust, other, 300_000, "2024-06-10"))
    return {"1": cust, "2": sup, "3": other}, rels, [], [], cust


@case("дробление закупок", "R4")
def _():
    cust, sup, big = ent("1", "Заказчик"), ent("2", "Поставщик"), ent("3", "Крупный")
    rels = [rel(str(100 + i), cust, sup, 180_000 + i * 10_000, f"2024-{i + 1:02d}-05") for i in range(7)]
    rels.append(rel("199", cust, big, 8_000_000, "2024-01-10"))
    return {"1": cust, "2": sup, "3": big}, rels, [], [], cust


@case("круговая схема", "R6")
def _():
    a, b = ent("1", "Организация А"), ent("2", "Организация Б")
    rels = [rel("101", a, b, 2_000_000, "2024-03-10"), rel("102", b, a, 1_800_000, "2024-04-10")]
    return {"1": a, "2": b}, rels, [], [], a


@case("фирма-однодневка", "R10")
def _():
    cust = ent("1", "Заказчик")
    young = ent("2", "Свежая ООО", registration_date="2026-08-10", capital=10_000)
    rels = [rel("101", cust, young, 5_000_000, "2026-11-01")]
    return {"1": cust, "2": young}, rels, [], [], young


@case("единственный участник", "C1")
def _():
    cust, sup = ent("1", "Заказчик"), ent("2", "Участник")
    t = Tender(id=1, customer_id=cust.id, subject="Поставка", procedure="аукцион",
               date="2025-05-10", submission_days=10, start_price=1_000_000)
    bids = [Bid(id=1, tender_id=1, supplier_id=sup.id, price=950_000, is_winner=True)]
    return {"1": cust, "2": sup}, [], [t], bids, cust


@case("идентичные цены", "C2")
def _():
    cust, s1, s2 = ent("1", "Заказчик"), ent("2", "Участник 1"), ent("3", "Участник 2")
    t = Tender(id=1, customer_id=cust.id, subject="Ремонт", procedure="открытый конкурс",
               date="2025-06-10", submission_days=15, start_price=2_000_000)
    bids = [Bid(id=1, tender_id=1, supplier_id=s1.id, price=1_500_000, is_winner=True),
            Bid(id=2, tender_id=1, supplier_id=s2.id, price=1_502_000, is_winner=False)]
    return {"1": cust, "2": s1, "3": s2}, [], [t], bids, cust


@case("пара соучастников", "C3")
def _():
    cust, winner, extra = ent("1", "Заказчик"), ent("2", "Победитель"), ent("3", "Технический")
    tenders, bids = [], []
    for i in range(4):
        tenders.append(Tender(id=i + 1, customer_id=cust.id, subject=f"Закупка {i}",
                              procedure="аукцион", date=f"2024-{i + 1:02d}-10",
                              submission_days=15, start_price=1_000_000))
        bids.append(Bid(id=2 * i + 1, tender_id=i + 1, supplier_id=winner.id,
                        price=850_000 + i * 1000, is_winner=True))
        bids.append(Bid(id=2 * i + 2, tender_id=i + 1, supplier_id=extra.id,
                        price=920_000 + i * 1000, is_winner=False))
    return {"1": cust, "2": winner, "3": extra}, [], tenders, bids, cust


@case("общий адрес контрагентов", "R2")
def _():
    cust = ent("1", "Заказчик")
    a = ent("2", "Фирма А", address="г. Москва, ул. Складская, 1")
    b = ent("3", "Фирма Б", address="г. Москва, ул. Складская, 1")
    rels = [rel("101", cust, a, 400_000, "2024-03-10"),
            rel("102", cust, b, 450_000, "2024-04-10")]
    return {"1": cust, "2": a, "3": b}, rels, [], [], cust


@case("аномальная цена контракта", "R3")
def _():
    cust = ent("1", "Заказчик")
    big = ent("2", "Крупный подрядчик")
    sups = [ent(str(i + 3), f"Поставщик {i}") for i in range(7)]
    rels = [rel("199", cust, big, 10_000_000, "2024-06-10")]
    rels += [rel(str(100 + i), cust, s, 100_000, f"2024-{i + 1:02d}-05") for i, s in enumerate(sups)]
    emap = {"1": cust, "2": big, **{str(i + 3): s for i, s in enumerate(sups)}}
    return emap, rels, [], [], cust


@case("взаимная зависимость с поставщиком", "R5")
def _():
    c1, c2 = ent("1", "Заказчик 1"), ent("2", "Заказчик 2")
    sup = ent("3", "Зависимый поставщик")
    rels = [rel("101", c1, sup, 6_000_000, "2024-02-10"),
            rel("102", c2, sup, 1_000_000, "2024-03-10")]
    return {"1": c1, "2": c2, "3": sup}, rels, [], [], sup


@case("ротация поставщиков", "R7")
def _():
    cust = ent("1", "Заказчик")
    sups = [ent(str(i + 2), f"Поставщик {i}") for i in range(3)]
    amounts = [100_000, 110_000, 105_000, 115_000, 95_000, 105_000]
    rels = []
    for i, amount in enumerate(amounts):
        rels.append(rel(str(100 + i), cust, sups[i % 3], amount, f"2024-{i + 1:02d}-10"))
    emap = {"1": cust, **{str(i + 2): s for i, s in enumerate(sups)}}
    return emap, rels, [], [], cust


@case("единичный крупный контракт", "R8")
def _():
    cust = ent("1", "Заказчик")
    big = ent("2", "Новый подрядчик")
    sups = [ent(str(i + 3), f"Поставщик {i}") for i in range(3)]
    rels = [rel("199", cust, big, 10_000_000, "2024-05-10")]
    rels += [rel(str(100 + i), cust, s, 100_000, f"2024-{i + 1:02d}-10") for i, s in enumerate(sups)]
    emap = {"1": cust, "2": big, **{str(i + 3): s for i, s in enumerate(sups)}}
    return emap, rels, [], [], cust


@case("закупки в конце года", "R9")
def _():
    cust = ent("1", "Заказчик")
    sups = [ent(str(i + 2), f"Поставщик {i}") for i in range(6)]
    months = ("10", "11", "12", "10", "11", "12")
    rels = [rel(str(100 + i), cust, s, 100_000 + i * 37_000, f"2024-{months[i]}-{i + 10}")
            for i, s in enumerate(sups)]
    emap = {"1": cust, **{str(i + 2): s for i, s in enumerate(sups)}}
    return emap, rels, [], [], cust


@case("нестандартное авансирование", "R11")
def _():
    cust = ent("1", "Заказчик")
    sup = ent("2", "Подрядчик")
    rels = [rel("101", cust, sup, 3_000_000, "2024-03-10", advance_share=0.7),
            rel("102", cust, sup, 2_000_000, "2024-05-10", advance_share=0.6),
            rel("103", cust, sup, 1_000_000, "2024-07-10", advance_share=0.3)]
    return {"1": cust, "2": sup}, rels, [], [], cust


@case("закупки у единственного поставщика", "R12")
def _():
    cust = ent("1", "Заказчик")
    sup = ent("2", "Поставщик")
    tenders = []
    for i in range(4):
        tenders.append(Tender(id=i + 1, customer_id=cust.id, subject=f"Закупка {i}",
                              procedure="закупка у единственного поставщика",
                              date=f"2024-{i + 1:02d}-10", submission_days=5,
                              start_price=200_000))
    for i in range(4, 6):
        tenders.append(Tender(id=i + 1, customer_id=cust.id, subject=f"Конкурс {i}",
                              procedure="аукцион", date=f"2024-{i + 1:02d}-10",
                              submission_days=15, start_price=500_000))
    return {"1": cust, "2": sup}, [], tenders, [], cust


@case("массовый руководитель", "R13")
def _():
    cust = ent("1", "Заказчик", director_id="Иванов И.И.")
    a = ent("2", "Фирма А", director_id="Иванов И.И.")
    b = ent("3", "Фирма Б", director_id="Иванов И.И.")
    rels = [rel("101", cust, a, 400_000, "2024-03-10"),
            rel("102", cust, b, 450_000, "2024-04-10")]
    return {"1": cust, "2": a, "3": b}, rels, [], [], cust


@case("общий бенефициар", "R14")
def _():
    cust = ent("1", "Заказчик", founder_id="Петров П.П.")
    sup = ent("2", "Поставщик", founder_id="Петров П.П.")
    rels = [rel("101", cust, sup, 900_000, "2024-03-10")]
    return {"1": cust, "2": sup}, rels, [], [], cust


@case("отсечение конкурентов", "C4")
def _():
    cust = ent("1", "Заказчик")
    winner = ent("2", "Победитель")
    other1 = ent("3", "Отклонённый 1")
    other2 = ent("4", "Отклонённый 2")
    t = Tender(id=1, customer_id=cust.id, subject="Поставка оборудования",
               procedure="аукцион", date="2025-05-10", submission_days=12,
               start_price=2_000_000)
    bids = [
        Bid(id=1, tender_id=1, supplier_id=winner.id, price=1_803_417, is_winner=True,
            attributes={"admitted": True}),
        Bid(id=2, tender_id=1, supplier_id=other1.id, price=1_852_113, is_winner=False,
            attributes={"admitted": False}),
        Bid(id=3, tender_id=1, supplier_id=other2.id, price=1_907_909, is_winner=False,
            attributes={"admitted": False}),
    ]
    return {"1": cust, "2": winner, "3": other1, "4": other2}, [], [t], bids, cust


def person(eid: str, name: str) -> Entity:
    return Entity(id=int(eid), name=name, entity_type="person",
                  external_id=eid, attributes={})


def hr(rid: str, src: Entity, tgt: Entity, rtype: str = "работает_в", **extra) -> Relation:
    return Relation(id=int(rid), source_id=src.id, target_id=tgt.id,
                    relation_type=rtype, weight=1.0,
                    attributes={"data_source": "eval_hr", **extra})


@case("родственник сотрудника у контрагента", "HR1")
def _():
    cust, sup = ent("1", "Заказчик"), ent("2", "Поставщик")
    employee, relative = person("10", "Сотрудник"), person("11", "Родственник")
    rels = [rel("100", cust, sup, 800_000, "2024-03-10"),
            hr("101", employee, cust), hr("102", relative, sup),
            hr("103", employee, relative, "родственник", kind="супруг(а)")]
    return {"1": cust, "2": sup, "10": employee, "11": relative}, rels, [], [], cust


@case("переход из заказчика в подрядчика", "HR2")
def _():
    cust, sup = ent("1", "Заказчик"), ent("2", "Поставщик")
    employee = person("10", "Бывший сотрудник")
    rels = [rel("100", cust, sup, 700_000, "2024-04-10"),
            hr("101", employee, sup),
            hr("102", employee, cust, "работал_в", until="2023-12-31")]
    return {"1": cust, "2": sup, "10": employee}, rels, [], [], cust


@case("родственник вне контрагента", None)
def _():
    cust, sup = ent("1", "Заказчик"), ent("2", "Поставщик")
    unrelated = ent("3", "Независимая организация")
    employee, relative = person("10", "Сотрудник"), person("11", "Родственник")
    rels = [rel("100", cust, sup, 400_000, "2024-03-10"),
            hr("101", employee, cust), hr("102", relative, unrelated),
            hr("103", employee, relative, "родственник")]
    return {"1": cust, "2": sup, "3": unrelated,
            "10": employee, "11": relative}, rels, [], [], cust


# ── Негативные контрольные кейсы ──
@case("здоровая конкуренция", None)
def _():
    cust = ent("1", "Заказчик")
    sups = [ent(str(i + 2), f"Поставщик {i}") for i in range(4)]
    rels = [rel(str(100 + i), cust, rng.choice(sups), 300_000 + i * 120_000, f"2024-{i % 12 + 1:02d}-10")
            for i in range(8)]
    tenders, bids = [], []
    for i in range(3):
        tenders.append(Tender(id=i + 1, customer_id=cust.id, subject=f"Закупка {i}",
                              procedure="открытый конкурс", date=f"2025-{i + 1:02d}-10",
                              submission_days=20, start_price=1_000_000))
        parts = rng.sample(sups, 3)
        prices = sorted(rng.sample(range(700_000, 950_000, 13_717), 3))
        for j, p in enumerate(prices):
            bids.append(Bid(id=3 * i + j + 1, tender_id=i + 1, supplier_id=parts[j].id,
                            price=p, is_winner=j == 0))
    emap = {"1": cust, **{str(i + 2): s for i, s in enumerate(sups)}}
    return emap, rels, tenders, bids, cust


@case("разные адреса и владельцы", None)
def _():
    cust = ent("1", "Заказчик", founder_id="Морозов М.М.")
    a = ent("2", "Фирма А", address="г. Москва, ул. Первая, 1", founder_id="Сидоров С.С.")
    b = ent("3", "Фирма Б", address="г. Москва, ул. Вторая, 2", founder_id="Кузнецов К.К.")
    rels = [rel("101", cust, a, 400_000, "2024-03-10"),
            rel("102", cust, b, 450_000, "2024-04-10")]
    return {"1": cust, "2": a, "3": b}, rels, [], [], cust


@case("конкурентная процедура без флагов", None)
def _():
    cust = ent("1", "Заказчик")
    s1, s2, s3 = ent("2", "Участник 1"), ent("3", "Участник 2"), ent("4", "Участник 3")
    t = Tender(id=1, customer_id=cust.id, subject="Поставка бумаги",
               procedure="открытый конкурс", date="2025-04-10", submission_days=20,
               start_price=1_200_000)
    bids = [
        Bid(id=1, tender_id=1, supplier_id=s1.id, price=813_417, is_winner=True),
        Bid(id=2, tender_id=1, supplier_id=s2.id, price=902_113, is_winner=False),
        Bid(id=3, tender_id=1, supplier_id=s3.id, price=1_011_909, is_winner=False),
    ]
    return {"1": cust, "2": s1, "3": s2, "4": s3}, [], [t], bids, cust


@case("равномерные закупки без авансов", None)
def _():
    cust = ent("1", "Заказчик")
    sups = [ent(str(i + 2), f"Поставщик {i}") for i in range(5)]
    amounts = [100_000, 110_000, 120_000, 130_000, 140_000]
    rels = [rel(str(100 + i), cust, s, amounts[i], f"2024-{i + 1:02d}-10", advance_share=0.2)
            for i, s in enumerate(sups)]
    emap = {"1": cust, **{str(i + 2): s for i, s in enumerate(sups)}}
    return emap, rels, [], [], cust


def main() -> None:
    stats: dict[str, dict] = {}
    pos_total = neg_total = 0
    for name, expect_rule, factory in CASES:
        emap, rels, tenders, bids, target = factory()
        emap = {int(k): v for k, v in emap.items()}  # ключи — числовые id сущностей
        _, signals = _analyze_rules(target, rels, emap, tenders, bids)
        fired = {s.rule for s in signals}
        positive_case = expect_rule is not None
        if positive_case:
            pos_total += 1
            st = stats.setdefault(expect_rule, {"tp": 0, "fp": 0, "fn": 0})
            if expect_rule in fired:
                st["tp"] += 1
            else:
                st["fn"] += 1
        else:
            neg_total += 1
            for r in fired:
                stats.setdefault(r, {"tp": 0, "fp": 0, "fn": 0})["fp"] += 1
        status = "OK " if (expect_rule in fired if positive_case else not fired) else "ПРОПУСК" if positive_case else "ЛОЖНОЕ"
        print(f"  [{status}] {name}: сработало {sorted(fired) or '—'}")

    print("\nПравило   TP  FP  FN   precision  recall")
    report = {"cases": len(CASES), "positive": pos_total, "negative": neg_total, "rules": {}}
    for rule in sorted(stats):
        st = stats[rule]
        prec = st["tp"] / (st["tp"] + st["fp"]) if st["tp"] + st["fp"] else None
        rec = st["tp"] / (st["tp"] + st["fn"]) if st["tp"] + st["fn"] else None
        report["rules"][rule] = {"tp": st["tp"], "fp": st["fp"], "fn": st["fn"],
                                 "precision": prec, "recall": rec}
        def fmt(value):
            return f"{value:.2f}" if value is not None else "  — "
        print(f"  {rule:<6} {st['tp']:>2} {st['fp']:>3} {st['fn']:>2}   {fmt(prec)}     {fmt(rec)}")

    out = Path("data/eval_report.json")
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nСохранено: {out}")


if __name__ == "__main__":
    main()
