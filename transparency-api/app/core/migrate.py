"""Лёгкая совместимость схемы для SQLite без Alembic.

На пилоте используется Alembic (P2-4). Пока приложение обязано запускаться
поверх уже существующей демо-базы, поэтому недостающие колонки добавляются
точечно и только если их действительно нет.
"""
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection


async def ensure_columns(conn: AsyncConnection) -> None:
    dialect = conn.dialect.name
    if dialect == "sqlite":
        await _ensure_columns(conn, "decisions", {
            "signal_key": "VARCHAR DEFAULT ''",
            "rule": "VARCHAR DEFAULT ''",
            "author": "VARCHAR DEFAULT ''",
            "status": "VARCHAR DEFAULT 'new'",
            "updated_at": "DATETIME",
        })
        # ID процедуры из внешнего реестра: нужен для связывания заявок.
        await _ensure_columns(conn, "tenders", {
            "external_id": "VARCHAR",
        })


async def _ensure_columns(conn: AsyncConnection, table: str,
                          additions: dict[str, str]) -> None:
    rows = (await conn.execute(text(f"PRAGMA table_info({table})"))).fetchall()
    if not rows:
        return
    existing = {row[1] for row in rows}
    for column, ddl in additions.items():
        if column not in existing:
            await conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))
