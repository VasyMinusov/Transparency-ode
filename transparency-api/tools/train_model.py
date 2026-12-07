"""Пересчёт model card: версия, checksum и holdout-метрики.

Запуск: uv run python tools/train_model.py
Результат: data/model_report.json + печать в stdout.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # корень transparency-api

from app.services.predictor import model_card

OUT = Path(__file__).resolve().parent.parent / "data" / "model_report.json"


def main() -> None:
    card = model_card()
    OUT.write_text(json.dumps(card, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(card, ensure_ascii=False, indent=2))
    print(f"\nСохранено: {OUT.relative_to(OUT.parent.parent)}")


if __name__ == "__main__":
    main()
