# transparency-api

Аналитическое API для подразделений по профилактике коррупционных
правонарушений. «Код прозрачности», направление 04, демонстрационный контур
`0.8.0`.

## Запуск

Требования: Python 3.14, [uv](https://docs.astral.sh/uv/).

```bash
uv sync                 # зависимости фиксируются uv.lock
uv run uvicorn app.main:app --reload
```

Swagger UI: http://127.0.0.1:8000/docs
Проверка: `uv run pytest` — 85 тестов.

## Документация

Полная техническая документация — в `../docs/`:
[индекс](../docs/00-индекс.md) · [архитектура](../docs/01-архитектура.md) ·
[API](../docs/02-api.md) · [экспертная система](../docs/03-экспертная-система.md) ·
[данные](../docs/04-данные-и-источники.md) · [развёртывание](../docs/05-развертывание.md) ·
[модель](../docs/06-модель.md) · [защита](../docs/07-защита-проекта.md) ·
[реестры](../docs/08-подключение-реестров.md) · [сценарий](../docs/09-сценарий-выступления.md)

## Структура

```
app/
├── main.py               # точка входа, lifespan, CORS, rate limit, health
├── core/                 # config, db, security, migrations, version
├── models/               # Entity, Relation, Tender, Bid, Decision, Document,
│                         # Declaration, AuditEvent, ImportBatch
├── schemas/              # Pydantic-схемы
├── adapters/             # procurement, tenders, hr, declarations, file_import
├── services/             # expert, agent, legal, predictor, graph_builder,
│                         # riskblend, documents, llm, registry_import, audit
├── api/v1/               # 15 роутеров
└── migrations/           # Alembic
data/mock_registries/     # синтетические моки (data_source, seed=42)
tests/                    # 85 тестов
tools/                    # eval_rules.py, tui_client.py
```

## Данные

Источник — синтетические наборы `data/mock_registries/`:
`procurement.json` (94 контракта, 11 заказчиков, 33 поставщика),
`tenders.json` (44 процедуры, 112 заявок), `hr.json` и `declarations.json`
(выключены по умолчанию). Каждая запись несёт `data_source`; синтетика нигде
не выдаётся за реальные данные. Персональные данные реальных лиц не
обрабатываются.

## Что работает

- `GET /api/v1/meta` — версия, объёмы, источники, модель, корпус.
- `GET /api/v1/entities/{id}/risk` — граф → XGBoost → SHAP → гипотеза.
- `GET /api/v1/entities/{id}/report` и `report.docx`.
- `GET /api/v1/signals`, `/contracts`, `/tenders` — правила R1–R14, C1–C4.
- `GET /api/v1/legal/*` — TF-IDF по корпусу НПА (27 конспектов, 6 актов).
- `GET/POST /api/v1/decisions` — решения по `signal_key` (человек в контуре).
- `GET/POST /api/v1/documents` — загрузка и очередь проверки.
- `GET/POST/PUT/DELETE /api/v1/imports/*` — JSON-схемы форматов, обработка
  JSON без файла, файловый импорт и история.
- `GET /api/v1/auth/me`, `/auth/roles` — три роли: `specialist`,
  `senior-specialist`, `admin`.
- `GET /api/v1/audit` — журнал аудита (роль `admin`).

## Экспертная система

14 контрактных правил (R1–R14), 4 процедурных (C1–C4), 2 кадровых (HR1–HR2,
синтетический мок) и 3 эвристики деклараций (D1–D3). У каждого сигнала: факты,
степень, НПА, методика, «что запросить». Это гипотезы, не юридическая
квалификация.

## Восходящий агент

- `GET /entities/{id}/agent-report` — корреляции и озвучивание.
- `GET /agent/overview` — сводка по сети.
- Провайдеры: `APP_LLM_PROVIDER=offline|ollama`; облачные не зарегистрированы.
- `offline` полностью детерминирован; Ollama только формулирует текст.
- TUI: `python tools/tui_client.py`.

## Качество

- Backend: 85 тестов (`pytest`).
- Правила: `make eval` → `data/eval_report.json` (25 кейсов).
- Модель: `data/model_report.json` (`xgb-risk-synth-1.1`).
- CI: lint, тесты, eval, PostgreSQL-паритет, фронтенд, E2E.

## Дорожная карта

- [x] graph_builder.py — NetworkX, центральности
- [x] predictor.py — XGBoost + SHAP
- [x] explainer.py — offline + Ollama
- [x] адаптеры hr.py, declarations.py (синтетические моки)
- [x] документы, декларации, импорт реестров, аудит, роли
- [ ] адаптер ЕИС, ЕГРЮЛ
- [ ] OCR для сканов
- [ ] валидация модели на исторических данных
