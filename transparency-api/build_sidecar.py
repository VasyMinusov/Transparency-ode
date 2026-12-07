"""Сборка backend в один исполняемый файл для Tauri sidecar.

Кладёт бинарник в transparency-client/src-tauri/binaries/ с суффиксом
Rust target triple — так его ожидает Tauri externalBin.
"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CLIENT = ROOT.parent / "transparency-client"
BINARIES = CLIENT / "src-tauri" / "binaries"
NAME = "transparency-api"


def host_triple() -> str:
    """Определить target triple текущего Rust-тулчейна."""
    try:
        output = subprocess.check_output(["rustc", "-vV"], text=True)
    except (OSError, subprocess.CalledProcessError) as error:
        raise SystemExit(
            "Не удалось запустить rustc. Передайте --target-triple явно."
        ) from error
    for line in output.splitlines():
        if line.startswith("host:"):
            return line.split(":", 1)[1].strip()
    raise SystemExit("В выводе rustc нет строки host:. Передайте --target-triple.")


def build(triple: str) -> Path:
    dist = ROOT / "build" / "sidecar"
    work = ROOT / "build" / "pyinstaller"
    spec = ROOT / "build"
    data_sep = os.pathsep
    spec.mkdir(parents=True, exist_ok=True)

    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--name",
        NAME,
        "--distpath",
        str(dist),
        "--workpath",
        str(work),
        "--specpath",
        str(spec),
        "--add-data",
        f"{ROOT / 'data' / 'mock_registries'}{data_sep}data/mock_registries",
        "--add-data",
        f"{ROOT / 'data' / 'legal_corpus.json'}{data_sep}data",
        "--hidden-import",
        "aiosqlite",
        "--collect-submodules",
        "uvicorn",
        "--collect-submodules",
        "sqlalchemy.dialects",
        "--collect-data",
        "xgboost",
        "--collect-binaries",
        "xgboost",
        "--collect-submodules",
        "shap",
        "--collect-submodules",
        "pydantic",
        "--collect-data",
        "certifi",
        "--exclude-module",
        "tkinter",
        "--exclude-module",
        "matplotlib",
        "--exclude-module",
        "IPython",
        "--exclude-module",
        "pytest",
        str(ROOT / "tools" / "sidecar_entry.py"),
    ]
    subprocess.run(command, check=True, cwd=ROOT)

    suffix = ".exe" if os.name == "nt" else ""
    built = dist / f"{NAME}{suffix}"
    if not built.is_file():
        raise SystemExit(f"PyInstaller не создал {built}")

    BINARIES.mkdir(parents=True, exist_ok=True)
    target = BINARIES / f"{NAME}-{triple}{suffix}"
    shutil.copy2(built, target)
    target.chmod(0o755)
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description="Собрать sidecar backend")
    parser.add_argument("--target-triple", help="Rust target triple для имени файла")
    args = parser.parse_args()
    triple = args.target_triple or host_triple()
    target = build(triple)
    size_mb = target.stat().st_size / (1024 * 1024)
    print(f"Sidecar готов: {target} ({size_mb:.1f} МБ)")


if __name__ == "__main__":
    main()
