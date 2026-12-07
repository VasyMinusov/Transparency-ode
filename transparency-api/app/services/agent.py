"""Восходящий агент: находит связи, идя от данных вверх (подход Palantir).

Гибридная модель:
- НИЗХОДЯЩАЯ часть — экспертная система (правила известных схем -> факты).
  Полностью детерминирована: правило либо сработало, либо нет.
- ВОСХОДЯЩАЯ часть — этот агент: корреляции в данных, которые НЕ зашиты
  в правила (кластеры аффилированности в сети, цепочки зависимостей,
  пересечения сигналов у соседей по графу). Найденные корреляции
  озвучиваются локальной моделью (Ollama) или детерминированным шаблоном.

Детерминированность: вход агента — структурированные факты и сигналы
(всегда одинаковые при одинаковых данных). LLM только формулирует текст
и кэшируется; в режиме offline агент полностью детерминирован.
"""
import hashlib
import json

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entity import Entity, Relation
from app.services.datacache import version
from app.services.expert import Signal, all_signals, analyze_entity
from app.services.llm import get_provider, narrate

_cache: dict[str, dict] = {}
_CACHE_LIMIT = 256


def _remember(key: str, value: dict) -> None:
    _cache[key] = value
    while len(_cache) > _CACHE_LIMIT:
        _cache.pop(next(iter(_cache)))


# ── Корреляции «снизу вверх»: что видно в данных, но не описано правилами ──
def _correlate(entity: Entity, relations: list[Relation],
               entities: dict[int, Entity], signals: list[Signal]) -> list[dict]:
    findings: list[dict] = []
    outgoing = [r for r in relations if r.source_id == entity.id]
    incoming = [r for r in relations if r.target_id == entity.id]

    # 1. Кластер общего адреса: контрагенты сущности + их соседи по адресу
    addr_of = {e.id: (e.attributes or {}).get("address") for e in entities.values()}
    cluster: dict[str, set[int]] = {}
    for e in entities.values():
        if addr_of.get(e.id):
            cluster.setdefault(addr_of[e.id], set()).add(e.id)
    involved = [c for c in cluster.values() if len(c) >= 2 and (c & {r.target_id for r in outgoing} or c & {r.source_id for r in incoming})]
    for c in involved:
        names = [entities[i].name for i in sorted(c)]
        findings.append({
            "type": "кластер_адресов",
            "description": f"В окружении сущности обнаружен кластер из {len(c)} организаций "
                           f"с общим адресом: {'; '.join(names)}. Проверить бенефициаров.",
            "related": names,
            "related_ids": sorted(c),
        })

    # 2. Пересечение сигналов у контрагентов
    neighbor_signals = [s for s in signals if s["entity_id"] != entity.id]
    if neighbor_signals:
        by_scheme: dict[str, dict[str, int]] = {}
        for s in neighbor_signals:
            by_scheme.setdefault(s["scheme"], {})[s["entity_name"]] = s["entity_id"]
        for scheme, members in by_scheme.items():
            names = list(members)
            findings.append({
                "type": "пересечение_сигналов",
                "description": f"Признак «{scheme}» встречается у {len(names)} связанных "
                               f"сущностей: {', '.join(names[:5])}. Возможна системная схема, "
                               f"а не разовое нарушение.",
                "related": names,
                "related_ids": list(members.values()),
                # facts нужны визуализации «Признаки по охвату» и offline-сводке
                "facts": {"схема": scheme, "число_сущностей": str(len(names))},
            })

    # 3. Концентрация потоков через посредников (2-hop)
    neighbors = {r.target_id for r in outgoing} | {r.source_id for r in incoming}
    for n in neighbors:
        n_out = [r for r in relations if r.source_id == n]
        n_in = [r for r in relations if r.target_id == n]
        if len(n_out) + len(n_in) >= 8:
            findings.append({
                "type": "концентрация_потоков",
                "description": f"Контрагент «{entities[n].name}» участвует в "
                               f"{len(n_out) + len(n_in)} контрактах сети — возможная роль "
                               f"посредника/прокладки. Проверить его выручку и учредителей.",
                "related": [entities[n].name],
                "related_ids": [n],
            })
    return findings


# ── Озвучивание корреляций ──
def _plural(n: int, one: str, few: str, many: str) -> str:
    n10, n100 = n % 10, n % 100
    if n10 == 1 and n100 != 11:
        return one
    if 2 <= n10 <= 4 and not (12 <= n100 <= 14):
        return few
    return many


def _inner_quotes(text: str) -> str:
    """Внутренние кавычки в названии схемы: «свой поставщик» → „свой поставщик“."""
    return text.replace("«", "„").replace("»", "“")


def _name_label(name: str) -> str:
    """Имя для текста: не удваивать кавычки, если они уже есть в названии."""
    return name if "«" in name else f"«{name}»"


def _offline_narration(entity_name: str, findings: list[dict]) -> str:
    """Сводка человекочитаемым текстом в Markdown: короткие абзацы и список проверок."""
    label = _name_label(entity_name)
    if not findings:
        return (f"**Вывод.** Восходящий анализ сети вокруг {label} не выявил "
                "корреляций сверх сработавших правил.\n\n"
                "Проверку стоит повторить после обновления данных.")

    by_type: dict[str, list[dict]] = {}
    for f_ in findings:
        by_type.setdefault(f_["type"], []).append(f_)

    count_word = _plural(len(findings), "корреляцию", "корреляции", "корреляций")
    lines = [f"**Сводка.** Анализ сети вокруг {label} выявил {len(findings)} {count_word}.", ""]

    bullets: list[str] = []
    checks: list[str] = []

    clusters = by_type.get("кластер_адресов", []) + by_type.get("сетевой_кластер", [])
    if clusters:
        members = sorted({m for c in clusters for m in c.get("related", [])})
        shown = ", ".join(members[:6]) + ("…" if len(members) > 6 else "")
        org_word = _plural(len(members), "организация", "организации", "организаций")
        bullets.append(f"**Общий адрес.** {len(members)} {org_word} связаны адресом: {shown}. "
                       "Вероятна скрытая аффилированность.")
        checks.append(f"Установить бенефициаров организаций: {shown}.")

    crosses = by_type.get("пересечение_сигналов", [])
    if crosses:
        strong = sorted(crosses, key=lambda f_: int(f_.get("facts", {}).get("число_сущностей", 0)),
                        reverse=True)[:3]
        desc = "; ".join(
            f"«{_inner_quotes(f_.get('facts', {}).get('схема', '—'))}» — "
            f"у {f_.get('facts', {}).get('число_сущностей', '—')} сущностей" for f_ in strong)
        bullets.append(f"**Системность.** Один и тот же признак повторяется у разных участников: {desc}. "
                       "Это указывает на устойчивую схему, а не разовое нарушение.")
        checks.append("Сверить, как связаны между собой носители повторяющегося признака.")

    hubs = by_type.get("концентрация_потоков", []) + by_type.get("узлы_сети", [])
    if hubs:
        names = list(dict.fromkeys(f_.get("related", ["—"])[0] for f_ in hubs))[:3]
        bullets.append(f"**Посредники.** Наибольшую проходимость контрактов имеют: {', '.join(names)}.")
        checks.append(f"Запросить выручку и учредителей: {', '.join(names)}.")

    if bullets:
        lines.extend(["**Что видно в данных:**", *[f"- {item}" for item in bullets], ""])
    if checks:
        lines.extend(["**Что проверить:**", *[f"- {item}" for item in checks], ""])

    lines.append("Все корреляции — гипотезы для проверки человеком, не выводы о нарушениях.")
    return "\n".join(lines)


def _prompt(entity_name: str, signals: list[Signal], findings: list[dict]) -> str:
    return (
        "Ты — аналитик подразделения по профилактике коррупционных правонарушений. "
        f"Сущность: {entity_name}. "
        f"Сработавшие правила: {[s.scheme for s in signals]}. "
        f"Корреляции в данных: {json.dumps(findings, ensure_ascii=False)}. "
        "Сформулируй сводку в Markdown: сначала 1–2 коротких абзаца (что видно в данных "
        "и почему это важно), затем список «Что проверить» из 3–5 пунктов, каждый пункт — "
        "одна строка. Только гипотезы, без обвинений. Без таблиц и заголовков. На русском."
    )


# ── Публичный API агента ──
async def agent_report(session: AsyncSession, entity: Entity) -> dict:
    relations = (await session.execute(select(Relation))).scalars().all()
    entities = {e.id: e for e in (await session.execute(select(Entity))).scalars().all()}
    verdict = await analyze_entity(session, entity)
    signals_all = await all_signals(session)

    findings = _correlate(entity, relations, entities, signals_all)
    digest = hashlib.md5(json.dumps(findings, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    key = f"report:{entity.id}:{version()}:{digest}"
    hit = key in _cache
    if not hit:
        fallback = _offline_narration(entity.name, findings)
        text = await narrate(_prompt(entity.name, verdict.signals, findings), fallback)
        _remember(key, {"narrative": text, "findings": findings,
                        "provider": get_provider().id, "cached": False})
    result = dict(_cache[key])
    result["cached"] = hit
    result["findings"] = findings
    return result


async def agent_overview(session: AsyncSession) -> dict:
    """Сводка по всей сети: сетевые кластеры без привязки к одной сущности."""
    relations = (await session.execute(select(Relation))).scalars().all()
    entities = {e.id: e for e in (await session.execute(select(Entity))).scalars().all()}
    addr_clusters: dict[str, list[str]] = {}
    for e in entities.values():
        addr = (e.attributes or {}).get("address")
        if addr:
            addr_clusters.setdefault(addr, []).append(e.name)
    clusters = [{"address": a, "members": n, "member_ids": [e.id for e in entities.values()
                 if (e.attributes or {}).get("address") == a]} for a, n in addr_clusters.items()
                if len(n) >= 2]
    top = sorted(entities.values(), key=lambda e: len([r for r in relations
                 if r.source_id == e.id or r.target_id == e.id]), reverse=True)[:5]
    findings = [
        {"type": "сетевой_кластер",
         "description": f"Адрес «{c['address']}» объединяет {len(c['members'])} организаций: "
                        f"{', '.join(c['members'])}.", "related": c["members"],
         "related_ids": c["member_ids"]}
        for c in clusters
    ]
    findings.append({
        "type": "узлы_сети",
        "description": "Наиболее связанные узлы сети: " +
                       ", ".join(f"«{e.name}»" for e in top) +
                       " — точки максимального влияния на потоки.",
        "related": [e.name for e in top],
        "related_ids": [e.id for e in top],
    })
    digest = hashlib.md5(json.dumps(findings, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    key = f"overview:{version()}:{digest}"
    if key not in _cache:
        fallback = ("**Сводка по сети.**\n\n"
                    + "\n".join(f"- {f['description']}" for f in findings)
                    + "\n\nВсе корреляции требуют проверки человеком.")
        prompt = ("Ты — антикоррупционный аналитик. Сетевые корреляции: "
                  f"{json.dumps(findings, ensure_ascii=False)}. "
                  "Сформулируй сводку по сети в Markdown: 1–2 коротких абзаца о главных узлах "
                  "риска, затем список «Что проверить» из 3–5 пунктов, каждый пункт — одна строка. "
                  "Только гипотезы, без таблиц и заголовков. На русском.")
        text = await narrate(prompt, fallback)
        _remember(key, {"narrative": text, "provider": get_provider().id})
    result = dict(_cache[key])
    result["findings"] = findings
    result["entities_count"] = len(entities)
    result["relations_count"] = len(relations)
    return result
