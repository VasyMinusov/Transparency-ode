"""Объяснения сигналов: гипотеза на естественном языке.

Гипотеза формируется детерминированным шаблоном: одинаковый вход → одинаковый
текст. Языковая модель для этого слоя не требуется; она используется только
в восходящем агенте для озвучивания корреляций.
"""
_cache: dict[tuple[str, float], str] = {}


_FACTOR_RU = {
    "degree": "число связей",
    "betweenness": "роль посредника в сети",
    "contracts_count": "число контрактов",
    "weight_ratio": "концентрация сумм (максимум к среднему)",
}


def _offline_hypothesis(entity_name: str, risk_score: float, factors: list[dict]) -> str:
    top = factors[0] if factors else {"name": "нет данных", "contribution": 0.0}
    factor_ru = _FACTOR_RU.get(top["name"], top["name"])
    return (
        f"Обнаружена повышенная активность сущности «{entity_name}» "
        f"(оценка риска {risk_score:.2f}). Ключевой фактор: {factor_ru} "
        f"(вклад {top['contribution']:+.3f}). Требуется проверка человеком."
    )


def hypothesis(entity_name: str, risk_score: float, factors: list[dict]) -> str:
    key = (entity_name, round(risk_score, 4))
    if key not in _cache:
        _cache[key] = _offline_hypothesis(entity_name, risk_score, factors)
    return _cache[key]
