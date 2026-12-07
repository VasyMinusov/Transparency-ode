"""P3-4: model card и детерминированность предиктивной модели."""
from app.services.predictor import MODEL_VERSION, RiskPredictor, model_card


def test_model_card_has_version_and_holdout_metrics():
    card = model_card()
    assert card["version"] == MODEL_VERSION
    assert card["name"] == "xgb-risk"
    assert len(card["checksum"]) == 16
    assert all(ch in "0123456789abcdef" for ch in card["checksum"])
    assert set(card["features"]) == {"degree", "betweenness", "contracts_count", "weight_ratio"}
    metrics = card["metrics"]
    assert 0.5 <= metrics["roc_auc"] <= 1.0
    assert 0.0 <= metrics["pr_auc"] <= 1.0
    assert 0.0 <= metrics["brier"] <= 1.0
    assert metrics["holdout_size"] > 0
    assert "Синтетические" in card["limitations"]


def test_predictor_is_deterministic():
    predictor = RiskPredictor.get()
    features = {"degree": 6.0, "betweenness": 0.15,
                "contracts_count": 9.0, "weight_ratio": 2.1}
    proba_a, factors_a = predictor.predict(features)
    proba_b, factors_b = predictor.predict(features)
    assert proba_a == proba_b
    assert factors_a == factors_b
    assert 0.0 <= proba_a <= 1.0
    assert len(factors_a) == 3
