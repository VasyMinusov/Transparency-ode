"""Асинхронный движок SQLAlchemy + сессия."""
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings
from app.core.migrate import ensure_columns

engine = create_async_engine(settings.database_url, echo=False)

if settings.database_url.startswith("sqlite"):
    @event.listens_for(engine.sync_engine, "connect")
    def _sqlite_pragmas(dbapi_connection, _connection_record) -> None:
        """WAL и busy_timeout: чтения не блокируются записью, ожидание — до 5 с."""
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def get_session():
    async with async_session() as session:
        yield session


async def init_db(base) -> None:
    async with engine.begin() as conn:
        await conn.run_sync(base.metadata.create_all)
        await ensure_columns(conn)
