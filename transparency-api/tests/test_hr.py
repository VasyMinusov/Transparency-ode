"""P3-2: синтетический кадровый адаптер и правила конфликта интересов."""
from app.adapters.hr import HrAdapter
from app.models.entity import Entity, Relation
from app.services.expert import _analyze_rules


def _org(eid: int, name: str) -> Entity:
    return Entity(id=eid, name=name, entity_type="org", external_id=str(eid), attributes={})


def _person(eid: int, name: str) -> Entity:
    return Entity(id=eid, name=name, entity_type="person",
                  external_id=f"EMP-{eid}", attributes={})


def _contract(rid: int, source: Entity, target: Entity) -> Relation:
    return Relation(id=rid, source_id=source.id, target_id=target.id,
                    relation_type="заключен_контракт", weight=1.0,
                    attributes={"amount": 500_000, "date": "2024-03-10"})


def _hr(rid: int, source: Entity, target: Entity, kind: str = "работает_в") -> Relation:
    return Relation(id=rid, source_id=source.id, target_id=target.id,
                    relation_type=kind, weight=1.0, attributes={"data_source": "hr_mock"})


def test_hr_adapter_contract():
    adapter = HrAdapter()
    rows = adapter.load()
    assert rows
    types = {row["relation_type"] for row in rows}
    assert {"работает_в", "работал_в", "родственник"} <= types
    for row in rows:
        assert row["source"]["type"] in {"org", "person"}
        assert row["target"]["type"] in {"org", "person"}
        assert row["attributes"]["data_source"] == "hr_mock"
    ok, detail = adapter.available()
    assert ok and "Синтетический" in detail


def test_hr1_relative_works_at_counterparty():
    customer, supplier = _org(1, "Заказчик"), _org(2, "Поставщик")
    employee, relative = _person(10, "Сотрудник"), _person(11, "Родственник")
    relations = [
        _contract(100, customer, supplier),
        _hr(101, employee, customer),
        _hr(102, relative, supplier),
        _hr(103, employee, relative, "родственник"),
    ]
    entities = {e.id: e for e in (customer, supplier, employee, relative)}

    _, signals = _analyze_rules(customer, relations, entities)
    hr = [signal for signal in signals if signal.rule == "HR1"]
    assert len(hr) == 1
    assert hr[0].severity == "high"
    assert "Родственник" in hr[0].facts["родственник"]
    assert hr[0].methodology


def test_hr2_former_employer_is_counterparty():
    customer, supplier = _org(1, "Заказчик"), _org(2, "Поставщик")
    employee = _person(10, "Бывший сотрудник")
    relations = [
        _contract(100, customer, supplier),
        _hr(101, employee, supplier),
        _hr(102, employee, customer, "работал_в"),
    ]
    entities = {e.id: e for e in (customer, supplier, employee)}

    _, signals = _analyze_rules(customer, relations, entities)
    hr = [signal for signal in signals if signal.rule == "HR2"]
    assert len(hr) == 1
    assert hr[0].facts["было"] == "Заказчик"
    assert hr[0].facts["стало"] == "Поставщик"


def test_hr_relations_do_not_inflate_contract_counts():
    customer, supplier = _org(1, "Заказчик"), _org(2, "Поставщик")
    employee = _person(10, "Сотрудник")
    relations = [
        _contract(100, customer, supplier),
        _hr(101, employee, customer),
    ]
    entities = {e.id: e for e in (customer, supplier, employee)}

    facts, _ = _analyze_rules(customer, relations, entities)
    by_name = {fact.name: fact.value for fact in facts}
    assert by_name["Контрактов в роли заказчика"] == "1"
    assert by_name["Контрактов в роли поставщика"] == "0"
