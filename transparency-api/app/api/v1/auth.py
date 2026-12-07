"""Текущая роль и матрица доступа.

Токены не возвращаются. Ответ помогает интерфейсу показать роль и права,
а также объяснить, почему действие недоступно.
"""
from fastapi import APIRouter, Request

from app.core.security import ROLE_LABELS, ROLE_RANK, Role, role_permissions, role_profile

router = APIRouter(prefix="/api/v1", tags=["auth"])

ROLE_ORDER = (Role.SPECIALIST, Role.SENIOR, Role.ADMIN)


@router.get("/auth/me")
async def auth_me(request: Request):
    """Роль текущего запроса. Без токенов — локальный администратор."""
    return role_profile(getattr(request.state, "role", None))


@router.get("/auth/roles")
async def auth_roles():
    """Справочник трёх ролей для интерфейса и документации."""
    return {
        "roles": [
            {
                "id": role,
                "label": ROLE_LABELS[role],
                "rank": ROLE_RANK[role],
                "permissions": role_permissions(role),
            }
            for role in ROLE_ORDER
        ],
        "local_role": {
            "id": Role.LOCAL,
            "label": ROLE_LABELS[Role.LOCAL],
            "permissions": role_permissions(Role.LOCAL),
        },
    }
