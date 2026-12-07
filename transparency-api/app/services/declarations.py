"""Эвристики по декларациям: расхождения — гипотезы, не выводы.

Правила сопоставляют доход, расходы, имущество и обязательства за один год.
Они не квалифицируют правонарушение и не заменяют проверку человеком.
"""
from typing import Any

D1_RATIO = 1.3
D1_MIN_DELTA = 100_000
D2_RATIO = 3.0
D3_RATIO = 2.0


def _money(value: float) -> str:
    return f"{value:,.0f}".replace(",", " ") + " ₽"


def _finding(code: str, title: str, severity: str, description: str) -> dict:
    return {
        "code": code,
        "title": title,
        "severity": severity,
        "description": description,
        "law_refs": ["fz-273"],
        "action": "Запросить письменные пояснения и подтверждающие документы.",
        "methodology": "Эвристика сопоставления доходов, расходов, имущества и "
                       "обязательств за один год. Не является юридической квалификацией.",
    }


def findings(declaration: Any) -> list[dict]:
    """Проверить одну декларацию. Возвращает список гипотез для человека."""
    income = float(getattr(declaration, "income_total", 0) or 0)
    expenses = float(getattr(declaration, "expenses_total", 0) or 0)
    property_value = float(getattr(declaration, "property_value", 0) or 0)
    liabilities = float(getattr(declaration, "liabilities_total", 0) or 0)
    if income <= 0:
        return []

    rows: list[dict] = []
    delta = expenses - income
    if expenses > income * D1_RATIO and delta >= D1_MIN_DELTA:
        severity = "high" if expenses > income * 2 else "medium"
        rows.append(_finding(
            "D1", "Расходы превышают доход", severity,
            f"Расходы {_money(expenses)} превышают доход {_money(income)} "
            f"на {_money(delta)} за год.",
        ))
    if property_value > income * D2_RATIO:
        severity = "high" if property_value > income * 5 else "medium"
        rows.append(_finding(
            "D2", "Имущество не соответствует доходу", severity,
            f"Стоимость имущества {_money(property_value)} превышает годовой доход "
            f"{_money(income)} более чем в {D2_RATIO:g} раза.",
        ))
    if liabilities > income * D3_RATIO and liabilities >= 500_000:
        rows.append(_finding(
            "D3", "Обязательства кратно превышают доход", "medium",
            f"Обязательства {_money(liabilities)} превышают годовой доход "
            f"{_money(income)} более чем в {D3_RATIO:g} раза.",
        ))
    return rows
