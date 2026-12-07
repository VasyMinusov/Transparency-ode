"""Роли и токены локального контура.

Модель проста и рассчитана на изолированную машину:
* токены задаются в окружении, а не в базе;
* нет токенов — локальный режим, все действия разрешены;
* есть токены — мутации требуют токен соответствующей роли;
* чтение остаётся открытым, кроме аудита.

Роли: specialist < senior-specialist < admin. Токен администратора
(APP_API_ADMIN_TOKEN) даёт полный доступ. Старые имена переменных
APP_API_TOKEN / APP_API_ANALYST_TOKEN / APP_API_VIEWER_TOKEN принимаются
для совместимости.
"""
from __future__ import annotations

import hmac
from enum import StrEnum

from fastapi import Request

from app.core.config import settings

TOKEN_HEADER = "X-API-Token"


class Role(StrEnum):
    SPECIALIST = "specialist"
    SENIOR = "senior-specialist"
    ADMIN = "admin"
    LOCAL = "local-admin"


ROLE_LABELS: dict[str, str] = {
    Role.SPECIALIST: "Специалист",
    Role.SENIOR: "Старший специалист",
    Role.ADMIN: "Администратор",
    Role.LOCAL: "Локальный администратор",
}

ROLE_RANK: dict[str, int] = {
    Role.SPECIALIST: 1,
    Role.SENIOR: 2,
    Role.ADMIN: 3,
    Role.LOCAL: 3,
}

# Права роли для интерфейса и документации. Это подсказка, а не замена
# серверной проверке: маршруты защищены через MUTATION_ROLES.
ROLE_PERMISSIONS: dict[str, tuple[str, ...]] = {
    Role.SPECIALIST: (
        "read",
        "decisions",
        "documents",
    ),
    Role.SENIOR: (
        "read",
        "decisions",
        "documents",
        "imports",
    ),
    Role.ADMIN: (
        "read",
        "decisions",
        "documents",
        "imports",
        "registries.manage",
        "settings",
        "audit",
        "load",
    ),
    Role.LOCAL: (
        "read",
        "decisions",
        "documents",
        "imports",
        "registries.manage",
        "settings",
        "audit",
        "load",
    ),
}


def tokens_configured() -> bool:
    return any((
        settings.api_admin_token,
        settings.api_senior_token,
        settings.api_specialist_token,
    ))


def role_for_token(token: str) -> str | None:
    """Сопоставить токен роли. Сравнение — постоянное по времени."""
    if not token:
        return None
    # От высоких ролей к низким: при совпадении нескольких токенов
    # действует более широкий доступ.
    for candidate, role in (
        (settings.api_admin_token, Role.ADMIN),
        (settings.api_senior_token, Role.SENIOR),
        (settings.api_specialist_token, Role.SPECIALIST),
    ):
        if candidate and hmac.compare_digest(token, candidate):
            return role
    return None


def request_role(request: Request) -> str | None:
    if not tokens_configured():
        return Role.LOCAL
    return role_for_token(request.headers.get(TOKEN_HEADER, ""))


def has_role(role: str | None, required: str) -> bool:
    if role is None:
        return False
    return ROLE_RANK.get(role, 0) >= ROLE_RANK[required]


def role_permissions(role: str | None) -> list[str]:
    if role is None:
        return []
    return list(ROLE_PERMISSIONS.get(role, ()))


def role_profile(role: str | None) -> dict:
    """Публичное описание роли для интерфейса и диагностики."""
    return {
        "role": role,
        "label": ROLE_LABELS.get(role or "", "Без токена"),
        "rank": ROLE_RANK.get(role or "", 0),
        "permissions": role_permissions(role),
        "tokens_configured": tokens_configured(),
        "local_mode": not tokens_configured(),
    }


# Маршруты, где мутация требует роль. Проверяются по порядку: более
# конкретный префикс должен идти раньше общего.
MUTATION_ROLES: tuple[tuple[str, str], ...] = (
    ("/api/v1/settings/llm", Role.ADMIN),
    ("/api/v1/load", Role.ADMIN),
    # Управление форматами и историей — администратор.
    ("/api/v1/imports/formats", Role.ADMIN),
    ("/api/v1/imports/history", Role.ADMIN),
    # Импорт данных — старший специалист и выше.
    ("/api/v1/imports", Role.SENIOR),
    ("/api/v1/decisions", Role.SPECIALIST),
    ("/api/v1/documents", Role.SPECIALIST),
    ("/api/v1/declarations", Role.SPECIALIST),
)

# Чтение, закрытое для всех кроме администратора.
ADMIN_READ_PREFIXES = ("/api/v1/audit",)

MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def required_role(method: str, path: str) -> str | None:
    """Минимальная роль для запроса или None, если запрос открыт."""
    if method in MUTATING_METHODS:
        for prefix, role in MUTATION_ROLES:
            if path.startswith(prefix):
                return role
        # Неизвестная мутация: не оставляем её без роли.
        return Role.SENIOR
    for prefix in ADMIN_READ_PREFIXES:
        if path.startswith(prefix):
            return Role.ADMIN
    return None
