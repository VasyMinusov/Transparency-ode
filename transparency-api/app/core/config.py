"""Конфигурация приложения. Все параметры — через переменные окружения с дефолтами."""
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="APP_")

    app_name: str = "transparency-api"
    database_url: str = "sqlite+aiosqlite:///./data/transparency.db"
    # Внешние точки входа выключены по умолчанию. Подключение — через адаптер.
    enabled_sources: str = "procurement_mock,tenders_mock"
    legal_provider: str = "local-corpus"
    legal_api_url: str = ""  # будущий внешний провайдер полных текстов НПА
    doc_extractor: str = "local"
    # Фиксированный seed для воспроизводимости (требование паспорта: детерминированность)
    random_seed: int = 42
    # Восходящий агент: offline (детерминированный шаблон) | ollama (локальная модель)
    # Токены трёх ролей. Пусто — локальный режим без проверки.
    # Новые имена — основные; старые принимаются для совместимости.
    api_admin_token: str = Field(
        default="",
        validation_alias=AliasChoices("APP_API_ADMIN_TOKEN", "APP_API_TOKEN"),
    )
    api_senior_token: str = Field(
        default="",
        validation_alias=AliasChoices("APP_API_SENIOR_TOKEN", "APP_API_ANALYST_TOKEN"),
    )
    api_specialist_token: str = Field(
        default="",
        validation_alias=AliasChoices("APP_API_SPECIALIST_TOKEN", "APP_API_VIEWER_TOKEN"),
    )
    # Ограничение дорогих чтений, запросов в минуту на клиента. 0 — выключено.
    rate_limit_per_minute: int = 0
    # Разрешённые источники для браузера: Tauri-окно и Vite-dev/E2E.
    cors_origins: str = (
        "http://localhost:1420,http://127.0.0.1:1420,"
        "http://127.0.0.1:1421,tauri://localhost,http://tauri.localhost"
    )
    llm_provider: str = "offline"
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.1:8b"

    @property
    def enabled_source_ids(self) -> set[str]:
        return {s.strip() for s in self.enabled_sources.split(",") if s.strip()}

    @property
    def cors_origin_list(self) -> list[str]:
        return [s.strip() for s in self.cors_origins.split(",") if s.strip()]


settings = Settings()
