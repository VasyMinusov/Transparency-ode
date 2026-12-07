"""Точка входа sidecar-сборки backend.

Запускается из упакованного приложения:
    transparency-api --host 127.0.0.1 --port <свободный порт>

При прямом запуске без APP_DATABASE_URL база кладётся в каталог данных
пользователя, а не в текущую директорию: иначе SQLite не может создать файл
рядом с бинарником и приложение падает на старте.
"""
import argparse
import os
import sys
from pathlib import Path


def default_database_url() -> str:
    """Путь к БД по умолчанию — тот же каталог, что использует Tauri."""
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    data_dir = base / "ru.ranepa.transparency"
    data_dir.mkdir(parents=True, exist_ok=True)
    return f"sqlite+aiosqlite:///{(data_dir / 'transparency.db').as_posix()}"


def main() -> None:
    parser = argparse.ArgumentParser(description="Код прозрачности — sidecar backend")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--log-level", default="info")
    args = parser.parse_args()

    # Настройки читаются при импорте app.main, поэтому env задаём до него.
    os.environ.setdefault("APP_DATABASE_URL", default_database_url())
    root = Path(__file__).resolve().parent.parent
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    import uvicorn

    from app.main import app

    uvicorn.run(app, host=args.host, port=args.port, log_level=args.log_level)


if __name__ == "__main__":
    main()
