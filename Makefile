# ══════════════════════════════════════════════════════════════════
#  Код прозрачности — управление проектом из корня репозитория
#  Запуск: make          (покажет список команд)
# ══════════════════════════════════════════════════════════════════
SHELL := /bin/bash

API_DIR   := transparency-api
CLIENT_DIR := transparency-client
PORT      ?= 8000
WEB_PORT  ?= 8080
RUN_DIR   := .run
COMPOSE   ?= docker compose
OLLAMA_URL   ?= http://127.0.0.1:11434
OLLAMA_MODEL ?= llama3.1:8b
OLLAMA_PULL  ?= 1

.PHONY: help install install-api install-client dev demo server client web run stop prod prod-stop prod-web prod-web-stop prod-web-logs prod-desktop prod-desktop-run test test-client test-e2e test-all lint eval tui migrate reset-db sidecar sidecar-verify sidecar-clean build-app stego-check clean clean-all

help: ## Список команд
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  make %-18s %s\n", $$1, $$2}'

# ── Установка ────────────────────────────────────────────────────
install: install-api install-client ## Установить всё (uv sync + pnpm install)

install-api:
	cd $(API_DIR) && uv sync

install-client:
	cd $(CLIENT_DIR) && pnpm install

# ── Запуск ───────────────────────────────────────────────────────
server: ## Запустить сервер данных (терминал 1)
	cd $(API_DIR) && uv run uvicorn app.main:app --port 8000 --reload

client: ## Запустить оконное приложение (терминал 2, нужен server)
	cd $(CLIENT_DIR) && pnpm tauri dev

web: ## Интерфейс в браузере без Tauri (терминал 2, нужен server)
	cd $(CLIENT_DIR) && pnpm dev

run: ## Запустить упакованный backend одной командой (PORT=8000)
	@mkdir -p $(RUN_DIR)
	@if ! ls $(CLIENT_DIR)/src-tauri/binaries/transparency-api-* >/dev/null 2>&1; then \
		echo "Sidecar не собран — собираем…"; \
		$(MAKE) sidecar; \
	fi
	@BIN=$$(ls $(CLIENT_DIR)/src-tauri/binaries/transparency-api-* 2>/dev/null | head -1); \
	if [ -z "$$BIN" ]; then echo "Sidecar не найден после сборки."; exit 1; fi; \
	echo $$$$ > $(RUN_DIR)/backend.pid; \
	echo "Backend: http://127.0.0.1:$(PORT) (PID $$$$, Ctrl+C или make stop — остановить)"; \
	exec "$$BIN" --host 127.0.0.1 --port $(PORT)

stop: ## Остановить backend, запущенный через make run/prod
	@PID=$$(cat $(RUN_DIR)/backend.pid 2>/dev/null); \
	if [ -n "$$PID" ] && kill -0 "$$PID" 2>/dev/null; then \
		pkill -TERM -P "$$PID" 2>/dev/null || true; \
		kill -TERM "$$PID" 2>/dev/null || true; \
		for i in $$(seq 1 20); do kill -0 "$$PID" 2>/dev/null || break; sleep 0.5; done; \
		kill -KILL "$$PID" 2>/dev/null || true; \
		pkill -KILL -P "$$PID" 2>/dev/null || true; \
		rm -f $(RUN_DIR)/backend.pid; \
		echo "Backend остановлен."; \
	else \
		rm -f $(RUN_DIR)/backend.pid; \
		echo "Backend через make run/prod не запущен."; \
	fi

prod: ## Prod-запуск: Ollama + sidecar backend (PORT, OLLAMA_MODEL, OLLAMA_PULL)
	@mkdir -p $(RUN_DIR)/logs
	@command -v ollama >/dev/null 2>&1 || { \
		echo "Ollama не установлена. Установите: https://ollama.com/download"; exit 1; }
	@PID=$$(cat $(RUN_DIR)/backend.pid 2>/dev/null); \
	if [ -n "$$PID" ] && kill -0 "$$PID" 2>/dev/null; then \
		echo "Backend уже запущен (PID $$PID). Сначала: make prod-stop"; exit 1; \
	fi; \
	rm -f $(RUN_DIR)/backend.pid
	@if ! curl -sf -m 2 $(OLLAMA_URL)/api/tags >/dev/null 2>&1; then \
		echo "Запускаем Ollama…"; \
		OLLAMA_HOST=$(OLLAMA_URL) nohup ollama serve >$(RUN_DIR)/logs/ollama.log 2>&1 & \
		echo $$! > $(RUN_DIR)/ollama.pid; \
		READY=0; \
		for i in $$(seq 1 30); do \
			if curl -sf -m 2 $(OLLAMA_URL)/api/tags >/dev/null 2>&1; then READY=1; break; fi; \
			sleep 1; \
		done; \
		if [ "$$READY" != "1" ]; then \
			echo "Ollama не поднялась за 30 с. Лог: $(RUN_DIR)/logs/ollama.log"; exit 1; \
		fi; \
	else \
		echo "Ollama уже запущена: $(OLLAMA_URL)"; \
	fi
	@if ! curl -sf -m 5 $(OLLAMA_URL)/api/tags | grep -Eq "\"(name|model)\": ?\"$(OLLAMA_MODEL)\""; then \
		if [ "$(OLLAMA_PULL)" = "1" ]; then \
			echo "Модель $(OLLAMA_MODEL) не найдена — скачиваем…"; \
			OLLAMA_HOST=$(OLLAMA_URL) ollama pull "$(OLLAMA_MODEL)"; \
		else \
			echo "Модель $(OLLAMA_MODEL) не найдена. Выполните: ollama pull $(OLLAMA_MODEL)"; \
			echo "Или запустите с OLLAMA_PULL=1, чтобы скачать автоматически."; \
			exit 1; \
		fi; \
	fi
	@if ! ls $(CLIENT_DIR)/src-tauri/binaries/transparency-api-* >/dev/null 2>&1; then \
		echo "Sidecar не собран — собираем…"; \
		$(MAKE) sidecar; \
	fi
	@BIN=$$(ls $(CLIENT_DIR)/src-tauri/binaries/transparency-api-* 2>/dev/null | head -1); \
	if [ -z "$$BIN" ]; then echo "Sidecar не найден после сборки."; exit 1; fi; \
	echo $$$$ > $(RUN_DIR)/backend.pid; \
	echo "Prod backend: http://127.0.0.1:$(PORT) · Ollama: $(OLLAMA_URL) · модель: $(OLLAMA_MODEL)"; \
	echo "Остановить: make prod-stop (Ctrl+C останавливает только backend)"; \
	exec env APP_LLM_PROVIDER=ollama APP_OLLAMA_URL=$(OLLAMA_URL) APP_OLLAMA_MODEL=$(OLLAMA_MODEL) \
		"$$BIN" --host 127.0.0.1 --port $(PORT)

prod-stop: stop ## Остановить prod: backend и Ollama, запущенную make prod
	@PID=$$(cat $(RUN_DIR)/ollama.pid 2>/dev/null); \
	if [ -n "$$PID" ] && kill -0 "$$PID" 2>/dev/null; then \
		kill -TERM "$$PID" 2>/dev/null || true; \
		for i in $$(seq 1 20); do kill -0 "$$PID" 2>/dev/null || break; sleep 0.5; done; \
		kill -KILL "$$PID" 2>/dev/null || true; \
		rm -f $(RUN_DIR)/ollama.pid; \
		echo "Ollama остановлена."; \
	else \
		rm -f $(RUN_DIR)/ollama.pid; \
		echo "Ollama не запускалась через make prod."; \
	fi

# ── Prod: два способа запустить весь стек ────────────────────────
prod-web: ## Prod веб-стек: API + интерфейс в Docker (http://127.0.0.1:8080)
	WEB_PORT=$(WEB_PORT) $(COMPOSE) up --build -d
	@echo "Ожидаем готовность стека…"
	@for i in $$(seq 1 60); do \
		if curl -fsS http://127.0.0.1:$(WEB_PORT)/healthz >/dev/null 2>&1; then \
			echo "Веб-интерфейс: http://127.0.0.1:$(WEB_PORT)"; \
			echo "API:           http://127.0.0.1:$(WEB_PORT)/api/v1"; \
			echo "Swagger:       http://127.0.0.1:$(WEB_PORT)/docs"; \
			echo "Остановить:    make prod-web-stop"; \
			exit 0; \
		fi; \
		sleep 2; \
	done; \
	echo "Стек не поднялся за 120 с. Логи: make prod-web-logs"; \
	exit 1

prod-web-stop: ## Остановить prod веб-стек (данные в volume сохраняются)
	$(COMPOSE) down
	@echo "Веб-стек остановлен. Данные остались в volume transparency-data."

prod-web-logs: ## Логи prod веб-стека (Ctrl+C — выйти)
	$(COMPOSE) logs -f --tail=100

prod-desktop: ## Prod десктоп: установщик со встроенным backend (весь стек внутри)
	$(MAKE) build
	@echo "Готовые артефакты: $(CLIENT_DIR)/src-tauri/target/release/bundle/"

prod-desktop-run: ## Собрать и запустить prod десктоп: окно + backend без Python
	$(MAKE) build-app
	@BIN=$(CLIENT_DIR)/src-tauri/target/release/transparency-client; \
	if [ ! -x "$$BIN" ]; then echo "Бинарник не найден: $$BIN"; exit 1; fi; \
	echo "Запуск десктоп-приложения (backend внутри)…"; \
	exec "$$BIN"


demo: ## Одной командой: сервер в фоне + приложение (Ctrl+C остановит всё)
	@echo "Запускаем сервер данных…"
	cd $(API_DIR) && uv run uvicorn app.main:app --port 8000 & SERVER_PID=$$!; \
	trap "kill $$SERVER_PID 2>/dev/null" EXIT; \
	sleep 3; \
	cd $(CLIENT_DIR) && pnpm tauri dev

# ── Проверки и инструменты ───────────────────────────────────────
test: ## Запустить тесты бэкенда
	cd $(API_DIR) && uv run pytest -v

test-client: ## Тесты фронтенда (Vitest + React Testing Library)
	cd $(CLIENT_DIR) && pnpm test

test-e2e: ## E2E критического пути (Playwright; поднимает сервер и Vite)
	cd $(CLIENT_DIR) && pnpm test:e2e

test-all: test test-client ## Все быстрые тесты: бэкенд + фронтенд

lint: ## Проверить код линтером
	cd $(API_DIR) && uv run ruff check .

tui: ## Терминальный клиент (нужен запущенный server)
	cd $(API_DIR) && uv run python tools/tui_client.py

eval: ## Оценка качества правил (precision/recall, пишет data/eval_report.json)
	cd $(API_DIR) && uv run python tools/eval_rules.py

migrate: ## Применить миграции Alembic (alembic upgrade head)
	cd $(API_DIR) && uv run alembic upgrade head

reset-db: ## Пересоздать базу данных (удалить transparency.db)
	rm -f $(API_DIR)/data/transparency.db
	@echo "База удалена. Она создастся заново при следующем запуске сервера."

stego-check: ## Извлечь скрытую фразу из иконки (LSB)
	cd $(CLIENT_DIR)/tools && python stego_lsb.py extract ../src-tauri/icons/icon.png

# ── Сборка и очистка ─────────────────────────────────────────────
sidecar: ## Собрать backend в один бинарник для упакованного приложения
	cd $(API_DIR) && uv run --group build python build_sidecar.py

sidecar-verify: ## Проверить sidecar: /health/ready, /meta, /signals, /graph
	cd $(API_DIR) && uv run python tools/verify_sidecar.py

sidecar-clean: ## Удалить sidecar и промежуточные артефакты PyInstaller
	rm -rf $(API_DIR)/build $(CLIENT_DIR)/src-tauri/binaries

build-app: sidecar ## Собрать release-приложение без установщика
	cd $(CLIENT_DIR) && pnpm tauri build --config src-tauri/tauri.sidecar.conf.json --no-bundle

build: sidecar ## Собрать дистрибутив приложения с встроенным backend
	cd $(CLIENT_DIR) && pnpm tauri build --config src-tauri/tauri.sidecar.conf.json

clean: ## Убрать артефакты сборки (dist, target, кэши)
	rm -rf $(CLIENT_DIR)/dist $(CLIENT_DIR)/src-tauri/target $(API_DIR)/build
	rm -rf $(CLIENT_DIR)/src-tauri/binaries
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true

clean-all: clean reset-db ## Полная очистка + удаление базы (зависимости не трогает)
