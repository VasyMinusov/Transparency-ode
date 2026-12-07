"""Проверка собранного sidecar без Python и uv.

Запускает бинарник из `transparency-client/src-tauri/binaries/` на свободном
порту с временной SQLite и проверяет /health/ready, /meta, /signals, /graph.
Процесс останавливается вместе с группой (PyInstaller onefile).
"""
import argparse
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BINARIES = ROOT.parent / "transparency-client" / "src-tauri" / "binaries"
NAME = "transparency-api"
TIMEOUT = 120


def find_binary(explicit: str | None) -> Path:
    if explicit:
        path = Path(explicit).expanduser().resolve()
        if not path.is_file():
            raise SystemExit(f"Бинарник не найден: {path}")
        return path
    candidates = sorted(
        p for p in BINARIES.glob(f"{NAME}-*") if p.is_file() and not p.name.endswith(".d")
    )
    if not candidates:
        raise SystemExit(
            f"Нет собранного sidecar в {BINARIES}. Сначала выполните: make sidecar"
        )
    return candidates[0]


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def request(url: str) -> tuple[int, bytes]:
    try:
        with urllib.request.urlopen(url, timeout=5) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


def wait_ready(base: str, process: subprocess.Popen) -> None:
    deadline = time.monotonic() + TIMEOUT
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise SystemExit(f"sidecar завершился с кодом {process.returncode}")
        try:
            status, body = request(f"{base}/health/ready")
            if status == 200 and json.loads(body).get("status") == "ready":
                return
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            pass
        time.sleep(0.5)
    raise SystemExit(f"sidecar не ответил /health/ready за {TIMEOUT} секунд")


def check_endpoints(base: str) -> None:
    checks = {
        "/api/v1/meta": lambda body: bool(json.loads(body).get("app_version")),
        "/api/v1/signals": lambda body: isinstance(json.loads(body), list),
        "/api/v1/graph": lambda body: "nodes" in json.loads(body),
    }
    for path, validate in checks.items():
        status, body = request(f"{base}{path}")
        if status != 200:
            raise SystemExit(f"{path}: HTTP {status}")
        if not validate(body):
            raise SystemExit(f"{path}: неожиданный ответ")
        print(f"  {path}: 200")


def stop(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            process.kill()


def main() -> None:
    parser = argparse.ArgumentParser(description="Проверить собранный sidecar")
    parser.add_argument("--binary", help="Путь к бинарнику (по умолчанию — последний в binaries/)")
    args = parser.parse_args()

    binary = find_binary(args.binary)
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(prefix="kp-sidecar-") as tmp:
        env = {
            **os.environ,
            "APP_DATABASE_URL": f"sqlite+aiosqlite:///{tmp}/transparency.db",
        }
        print(f"Проверяем {binary.name} на порту {port}…")
        log_path = Path(tmp) / "sidecar.log"
        with log_path.open("wb") as log:
            process = subprocess.Popen(
                [str(binary), "--host", "127.0.0.1", "--port", str(port),
                 "--log-level", "warning"],
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            try:
                wait_ready(base, process)
                print("  /health/ready: ready")
                check_endpoints(base)
            except SystemExit:
                tail = log_path.read_text(errors="replace")[-2000:].strip()
                if tail:
                    print(tail, file=sys.stderr)
                raise
            finally:
                stop(process)
    print(f"Sidecar исправен: {binary} ({binary.stat().st_size / 1024 / 1024:.0f} МБ)")


if __name__ == "__main__":
    main()
