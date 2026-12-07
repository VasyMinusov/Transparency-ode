"""Проверка конкретного контракта.

`party_severity` — риск сторон (агрегат по сущностям).
`contract_flags` — что именно видно в самом контракте: аванс, аномальная сумма,
конец года, единственный контракт поставщика. Это разные вещи, и UI показывает
их раздельно.
"""


def contract_flags(relation, customer_avg: float,
                   customer_contracts: int, supplier_contracts: int) -> list[dict]:
    attrs = relation.attributes or {}
    flags: list[dict] = []
    amount = float(attrs.get("amount", 0) or 0)
    advance = float(attrs.get("advance_share", 0.3) or 0)
    date = str(attrs.get("date", ""))

    if advance > 0.5:
        flags.append({"code": "K1", "label": "Аванс выше 50% суммы", "severity": "high"})
    if customer_avg > 0 and amount > 3 * customer_avg and customer_contracts >= 4:
        flags.append({"code": "K2", "label": "Сумма более чем втрое выше средней у заказчика",
                      "severity": "medium"})
    if len(date) >= 7 and date[5:7] in ("10", "11", "12"):
        flags.append({"code": "K3", "label": "Заключён в IV квартале", "severity": "medium"})
    if supplier_contracts == 1 and customer_contracts >= 4:
        flags.append({"code": "K4", "label": "Единственный контракт поставщика",
                      "severity": "medium"})
    return flags


def flags_severity(flags: list[dict]) -> str:
    if any(f["severity"] == "high" for f in flags):
        return "high"
    return "medium" if flags else "none"
