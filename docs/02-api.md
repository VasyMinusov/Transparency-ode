# API (REST, префикс `/api/v1`)

**Версия:** 1.1  
**Дата:** 06.12.2026  
**Спецификация:** OpenAPI 3.1, Swagger UI — `http://127.0.0.1:8000/docs`

## Общие правила

- Формат — JSON. Ответы списков поддерживают `limit`/`offset` и отдают
  заголовок `X-Total-Count`, если он предусмотрен роутом.
- Ошибки — `{"detail": "..."}`. Коды: `401` нет/неверный токен, `403`
  недостаточная роль, `404` объект не найден, `409` конфликт (повторная
  загрузка документа, уже проверенный документ), `413` файл больше 10 МБ,
  `415` неподдерживаемый формат, `422` ошибка валидации, `429` превышен лимит,
  `503` недоступен внешний компонент (Ollama, БД).
- Каждый ответ содержит `X-Request-ID`.
- Мутации принимают `X-Actor` (ASCII или percent-encoded) и пишут событие в
  `audit_events`.
- Дорогие чтения (`/graph`, `/signals`, `/laws`, `/legal/acts`) отдают `ETag`;
  `If-None-Match` → `304` без тела.
- При `APP_RATE_LIMIT_PER_MINUTE > 0` маршруты `/graph`, `/signals`, `/agent`,
  `/report` ограничены; превышение — `429` с `Retry-After`.

## Роли и токены

| Переменная | Роль | Что разрешено |
|---|---|---|
| `APP_API_ADMIN_TOKEN` | `admin` | всё: форматы реестров, история, аудит, настройки LLM, `/load` |
| `APP_API_SENIOR_TOKEN` | `senior-specialist` | решения, документы, импорт реестров, декларации |
| `APP_API_SPECIALIST_TOKEN` | `specialist` | чтение, решения по сигналам, проверка документов |
| не заданы | `local-admin` | локальный режим без проверок |

Старые имена `APP_API_TOKEN`, `APP_API_ANALYST_TOKEN`, `APP_API_VIEWER_TOKEN`
принимаются как синонимы администратора, старшего специалиста и специалиста.
Порядок ролей: `specialist < senior-specialist < admin`.
Подписи в интерфейсе: «Специалист», «Старший специалист», «Администратор».

`GET /api/v1/auth/me` возвращает текущую роль, подпись, ранг и права.
`GET /api/v1/auth/roles` — справочник трёх ролей. Токены в ответах не
возвращаются.

Мутации требуют `X-API-Token`: без токена — `401`, с недостаточной ролью — `403`.
`GET /audit` доступен только `admin` (в локальном режиме — всем).
Неизвестная мутация по умолчанию требует `senior-specialist`.

## Служебные

| Метод | Путь | Описание |
|---|---|---|
| GET | `/health` | Статус, имя приложения, версия |
| GET | `/health/live` | Процесс жив |
| GET | `/health/ready` | Проверка БД; `503`, если БД недоступна |
| GET | `/api/v1/meta` | Версия, версия данных, объёмы, источники, модель, корпус, провайдеры |
| GET | `/api/v1/auth/me` | Текущая роль, подпись, ранг, права; токен не раскрывается |
| GET | `/api/v1/auth/roles` | Справочник трёх ролей |

`/meta` — главный источник цифр для документации и выступления.

## Сущности и отчёты

| Метод | Путь | Описание |
|---|---|---|
| GET | `/entities?q=&entity_type=&limit=&offset=` | Поиск по названию/ИНН, без учёта регистра |
| GET | `/entities/{id}` | Карточка сущности |
| GET | `/entities/{id}/relations` | Связи сущности |
| GET | `/entities/{id}/risk` | XGBoost + SHAP + гипотеза |
| GET | `/entities/{id}/report` | Отчёт: риск, факторы, контрагенты, источники |
| GET | `/entities/{id}/report.docx` | DOCX-отчёт по сущности |
| GET | `/entities/{id}/verdict` | Вердикт: факты → признаки → НПА → рекомендация |
| GET | `/graph` | Граф целиком: узлы с риском + рёбра |

`/report`, `/risk` и `/graph` используют смешанную оценку ML + правила
(`blend_risk`), поэтому риск узла в графе совпадает с риском в отчёте.

## Экспертная система

| Метод | Путь | Описание |
|---|---|---|
| GET | `/signals?severity=&rule=&entity_id=&q=&limit=&offset=` | Лента сигналов (кэш по версии данных) |
| GET | `/contracts?severity=&customer_id=&supplier_id=&q=&date_from=&date_to=&amount_min=&amount_max=&sort=&limit=&offset=` | Контракты: риск сторон (`party_severity`), флаги контракта (`contract_flags`), итог (`severity`) |
| GET | `/tenders?severity=&flag=&customer_id=&q=&sort=&limit=&offset=` | Процедуры: флаги C1–C4, победитель |
| GET | `/tenders/{id}` | Карточка процедуры: заявки, `admitted`, победитель |
| GET | `/laws` | Нормативная база: акты и аннотации |

`party_severity` — агрегированный риск сторон контракта.
`contract_flags` — признаки конкретного контракта (например, аванс).
`check_status` — итоговая проверка контракта: `высокая_степень`,
`средняя_степень`, `в_норме`.

## Документы и очередь проверки

| Метод | Путь | Описание |
|---|---|---|
| GET | `/documents/extractors` | Доступные экстракторы: локальный, внешний — точка входа |
| POST | `/documents` | Загрузка TXT/DOCX/PDF до 10 МБ; локальное извлечение фактов |
| GET | `/documents?status=&limit=&offset=` | Очередь документов; `X-Total-Count` |
| GET | `/documents/{id}` | Документ, факты, провенанс, решение проверяющего |
| POST | `/documents/{id}/review` | Подтверждение/отклонение; в граф идут только выбранные факты |

Загрузка: `multipart/form-data`, поле `file`. Документ получает `sha256`;
повторная загрузка того же файла — `409`. Статусы: `pending`, `approved`,
`rejected`. Проверка уже обработанного документа — `409`.

Тело проверки:

```json
{
  "status": "approved",
  "note": "Проверено, факты подтверждены",
  "accepted_indexes": [0, 1, 2]
}
```

`accepted_indexes = null` — принять все факты. Подтверждение создаёт сущности
с `data_source=document_upload` и ссылкой на документ. Автоматических обвинений
и связей без проверки человека нет.

## Декларации (синтетический макет)

| Метод | Путь | Описание |
|---|---|---|
| GET | `/declarations?year=&q=&limit=&offset=` | Строки деклараций + гипотезы (`findings`) |
| GET | `/declarations/years` | Годы и число деклараций |
| GET | `/declarations/{id}` | Одна декларация с гипотезами |

Схема: доход, расходы, имущество, обязательства, родственники. Эвристики D1–D3
сравнивают суммы за год и возвращают `severity`, описание, нормы и «что
запросить». Это гипотезы, не юридическая квалификация. Источник
`declarations_mock` выключен по умолчанию.

## Реестры: техническое управление

| Метод | Путь | Роль | Описание |
|---|---|---|---|
| GET | `/imports/formats` | чтение | Каталог встроенных и пользовательских форматов |
| POST | `/imports/formats/validate` | `admin` | Проверить JSON-схему без сохранения |
| POST | `/imports/formats` | `admin` | Создать пользовательский формат |
| PUT | `/imports/formats/{id}` | `admin` | Изменить пользовательский формат |
| DELETE | `/imports/formats/{id}` | `admin` | Удалить пользовательский формат |
| GET | `/imports/formats/{id}/template?fmt=csv/json` | чтение | Шаблон выгрузки |
| POST | `/imports/preview` | `senior-specialist` | Разбор файла без записи в БД |
| POST | `/imports/commit` | `senior-specialist` | Импорт корректных строк + история и аудит |
| POST | `/imports/json/preview` | `senior-specialist` | Разбор JSON-массива без файла |
| POST | `/imports/json/commit` | `senior-specialist` | Импорт JSON-массива без файла |
| GET | `/imports/history?format_id=&limit=&offset=` | чтение | История загрузок |
| DELETE | `/imports/history/{id}` | `admin` | Удалить запись истории |

Встроенные форматы: `contracts`, `tenders`, `bids`, `declarations`,
`relations`. Пользовательский формат описывается JSON-схемой:

```json
{
  "id": "custom_relations",
  "title": "Мой реестр связей",
  "description": "Выгрузка аффилированности",
  "target": "relations",
  "capabilities": ["relations"],
  "fields": [
    {"key": "source_name", "label": "Источник", "type": "text",
     "required": true, "example": "ООО «Альфа»", "aliases": ["откуда"]}
  ],
  "sample": [{"source_name": "ООО «Альфа»"}]
}
```

`target`: `relations`, `tenders`, `bids`, `declarations`. `type` поля:
`text`, `number`, `int`, `bool`, `date`. ID — строчные латинские буквы,
цифры, `-` и `_`; ID встроенных форматов зарезервированы. Схема хранится в
таблице `registry_formats`.

Файловые `preview` и `commit` принимают `multipart/form-data`: `file`,
`format_id`, необязательный `mapping` (JSON-объект «поле формата → колонка
файла»). JSON-обработка принимает `{format_id, rows|data, mapping, filename}`.
CSV (`,` `;` tab) или JSON-массив объектов. Лимит — 10 МБ и 50 000 строк.

После импорта данные получают метку `data_source=import:<файл>` и сразу
участвуют в графе, сигналах и отчётах. Импорт требует роль
`senior-specialist` и выше. Импорт идемпотентен по естественным ключам;
каждая загрузка пишется в `import_batches` и аудит. Удаление записи истории
не откатывает созданные данные.

## Восходящий агент и LLM

| Метод | Путь | Описание |
|---|---|---|
| GET | `/entities/{id}/agent-report` | Корреляции в сети + озвучивание LLM |
| GET | `/agent/overview` | Сводка по всей сети |
| GET/POST | `/settings/llm` | Провайдер (`offline`/`ollama`), URL, модель, статусы |
| GET | `/settings/llm/models` | Установленные локальные модели Ollama |
| POST | `/settings/llm/models/pull` | Фоновое скачивание модели |
| GET | `/settings/llm/models/pulls` | Статусы загрузок |
| DELETE | `/settings/llm/models/{name}` | Удаление модели |

`ollama_url` принимается только для `localhost`/`127.0.0.1`/`::1`.
Настройки LLM требуют роль `admin`. Внешние облачные провайдеры не
зарегистрированы.

## Правовой слой

| Метод | Путь | Описание |
|---|---|---|
| GET | `/legal/search?q=&act=&top_k=` | Поиск статей (TF-IDF), фильтр по акту |
| GET | `/legal/acts` | Акты + группировка по статьям (`grouped`) |
| GET | `/legal/articles/{id}` | Статья по идентификатору |
| GET | `/legal/providers` | Провайдеры: локальный корпус и внешняя точка входа |

`q` — минимум 2 символа. `top_k` ограничен 20. Корпус — конспекты, не
официальные тексты.

## Человек в контуре

| Метод | Путь | Описание |
|---|---|---|
| POST | `/decisions` | Решение по сигналу: `entity_id`, `signal_key`, `rule`, `author`, `status`, комментарий |
| GET | `/decisions?entity_id=&signal_key=&status=&author=&limit=&offset=` | Журнал решений |
| POST | `/load` | Перезагрузка контрактного адаптера + инвалидация кэшей |
| GET | `/audit?action=&actor=&object_type=&limit=&offset=` | Журнал аудита, только `admin` |

`status`: `new` | `in_review` | `confirmed` | `rejected`. Поле `decision`
(`confirmed`/`rejected`) сохранено для обратной совместимости. Решение
привязывается к `signal_key`, поэтому у одной организации можно подтвердить
один признак и отклонить другой.

`POST /load` требует роль `admin` и перезагружает только контрактный адаптер;
тендеры и заявки при старте загружаются отдельным seed-вызовом.

## Примеры

```bash
curl "http://127.0.0.1:8000/api/v1/legal/search?q=дача%20взятки%20посредник&act=УК%20РФ"
curl "http://127.0.0.1:8000/api/v1/tenders?flag=C4"
curl -H "X-API-Token: $APP_API_SPECIALIST_TOKEN" \
  -H "X-Actor: specialist@example.local" \
  -H "Content-Type: application/json" \
  -d '{"entity_id":1,"signal_key":"R2:1:abc","rule":"R2","status":"confirmed","comment":"Проверено"}' \
  "http://127.0.0.1:8000/api/v1/decisions"
```
