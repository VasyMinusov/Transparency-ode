"""Предиктивная модель риска: XGBoost + SHAP.

Обучение на синтетике с фиксированным seed=42: одинаковые входные данные и
условия → одинаковый результат (требование паспорта о детерминированности).
Holdout-метрики считаются отдельной моделью на фиксированном split и
показываются в `/meta` и model card (`docs/06-модель.md`).
"""
import hashlib
from typing import ClassVar

import numpy as np
import pandas as pd
import shap
import xgboost as xgb
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score

FEATURES = ["degree", "betweenness", "contracts_count", "weight_ratio"]
MODEL_NAME = "xgb-risk"
MODEL_VERSION = "xgb-risk-synth-1.1"
TRAINING_DATA = "synthetic, seed=42, n=1000"
LIMITATIONS = (
    "Синтетические данные и ручная разметка. Модель — вспомогательный сигнал, "
    "не юридический вывод и не основание для кадровых решений."
)


def _label(X: pd.DataFrame) -> np.ndarray:
    """Ручная разметка синтетики под диапазоны мок-данных."""
    return (((X["contracts_count"] >= 6) & (X["weight_ratio"] > 1.4)) |
            (X["weight_ratio"] > 2.8) |
            ((X["degree"] >= 10) & (X["betweenness"] > 0.03))).astype(int)


def _dataset(rng: np.random.Generator, n: int) -> tuple[pd.DataFrame, np.ndarray]:
    X = pd.DataFrame({
        "degree": rng.poisson(3, n).astype(float),
        "betweenness": rng.beta(2, 5, n),
        "contracts_count": rng.poisson(4, n).astype(float),
        "weight_ratio": np.abs(rng.normal(1.5, 0.8, n)) + 1.0,
    })
    return X, _label(X)


def _new_model() -> xgb.XGBClassifier:
    return xgb.XGBClassifier(
        n_estimators=50, max_depth=3, random_state=42, tree_method="hist"
    )


def _holdout_metrics() -> dict:
    """Детерминированный holdout: 75/25, отдельный seed, не влияет на рабочую модель."""
    rng = np.random.default_rng(7)
    X, y = _dataset(rng, 2000)
    split = 1500
    model = _new_model()
    model.fit(X.iloc[:split], y[:split])
    proba = model.predict_proba(X.iloc[split:])[:, 1]
    return {
        "roc_auc": round(float(roc_auc_score(y[split:], proba)), 4),
        "pr_auc": round(float(average_precision_score(y[split:], proba)), 4),
        "brier": round(float(brier_score_loss(y[split:], proba)), 4),
        "holdout_size": int(len(y) - split),
        "positive_rate": round(float(y.mean()), 4),
    }


class RiskPredictor:
    _instance: RiskPredictor | None = None
    metrics: ClassVar[dict] = {}

    def __init__(self) -> None:
        self.model = self._train_on_synthetic()
        self.checksum = hashlib.sha256(self.model.get_booster().save_raw()).hexdigest()[:16]
        self.explainer = shap.TreeExplainer(self.model)
        if not RiskPredictor.metrics:
            RiskPredictor.metrics = _holdout_metrics()

    @classmethod
    def get(cls) -> RiskPredictor:
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    @staticmethod
    def _train_on_synthetic() -> xgb.XGBClassifier:
        X, y = _dataset(np.random.default_rng(42), 1000)
        model = _new_model()
        model.fit(X, y)
        return model

    def predict(self, features: dict) -> tuple[float, list[dict]]:
        """Возвращает (оценка риска 0..1, топ-3 фактора по модулю вклада SHAP)."""
        row = pd.DataFrame([{k: float(features.get(k, 0.0)) for k in FEATURES}])
        proba = float(self.model.predict_proba(row)[0][1])
        shap_values = self.explainer.shap_values(row)[0]
        factors = [
            {"name": name, "value": float(row[name].iloc[0]), "contribution": float(sv)}
            for name, sv in zip(FEATURES, shap_values, strict=True)
        ]
        factors.sort(key=lambda f: abs(f["contribution"]), reverse=True)
        return proba, factors[:3]


def model_card() -> dict:
    """Данные для `/meta` и отчёта: версия, признаки, holdout-метрики, ограничения."""
    predictor = RiskPredictor.get()
    return {
        "name": MODEL_NAME,
        "version": MODEL_VERSION,
        "checksum": predictor.checksum,
        "trained_on": TRAINING_DATA,
        "features": FEATURES,
        "metrics": RiskPredictor.metrics,
        "limitations": LIMITATIONS,
    }
