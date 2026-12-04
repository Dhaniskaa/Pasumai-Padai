"""Crop recommendation: dataset loading, preprocessing, training, evaluation and prediction.

Dataset: Kaggle "Crop Recommendation Dataset" (Atharva Ingle), file Crop_recommendation.csv,
columns N, P, K, temperature, humidity, ph, rainfall, label. Placed by the developer at
datasets/crop_recommendation/Crop_recommendation.csv. Nothing here fabricates data.
"""
import hashlib
import json
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import accuracy_score, classification_report, f1_score, top_k_accuracy_score
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.pipeline import Pipeline

FEATURES = ["N", "P", "K", "temperature", "humidity", "ph", "rainfall"]
TARGET = "label"
DATASET_RELPATH = Path("crop_recommendation") / "Crop_recommendation.csv"
MODEL_FILENAME = "crop_rf.joblib"
METRICS_FILENAME = "crop_rf_metrics.json"


class ModelNotAvailable(RuntimeError):
    pass


def load_dataset(path: Path) -> tuple[pd.DataFrame, pd.Series]:
    if not path.exists():
        raise FileNotFoundError(
            f"Dataset not found at {path}. Download Crop_recommendation.csv from Kaggle and place it there "
            "(see datasets/README.md)."
        )
    df = pd.read_csv(path)
    missing = [c for c in FEATURES + [TARGET] if c not in df.columns]
    if missing:
        raise ValueError(f"Dataset is missing columns {missing}. Expected {FEATURES + [TARGET]}.")
    df = df[FEATURES + [TARGET]].dropna(subset=[TARGET])
    df[FEATURES] = df[FEATURES].apply(pd.to_numeric, errors="coerce")
    df[TARGET] = df[TARGET].astype(str).str.strip().str.lower()
    return df[FEATURES], df[TARGET]


def build_pipeline(seed: int = 42) -> Pipeline:
    # Median imputation lets farmers skip unknown soil tests; the API flags such predictions.
    return Pipeline([
        ("impute", SimpleImputer(strategy="median")),
        # min_samples_leaf keeps the saved model small (tens of MB, not hundreds) with the same accuracy.
        ("rf", RandomForestClassifier(n_estimators=200, min_samples_leaf=3, random_state=seed, n_jobs=-1, class_weight="balanced")),
    ])


def train(dataset_path: Path, out_dir: Path, seed: int = 42) -> dict:
    X, y = load_dataset(dataset_path)
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, stratify=y, random_state=seed)
    pipe = build_pipeline(seed).fit(X_tr, y_tr)
    pred = pipe.predict(X_te)
    cv = cross_val_score(build_pipeline(seed), X, y, cv=StratifiedKFold(5, shuffle=True, random_state=seed), n_jobs=-1)
    proba = pipe.predict_proba(X_te)

    def topk(k: int) -> float:  # with k or fewer classes every answer is in the top k
        n = len(pipe.classes_)
        return 1.0 if n <= k else round(float(top_k_accuracy_score(y_te, proba, k=k, labels=pipe.classes_)), 4)

    metrics = {
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "dataset": str(dataset_path.name),
        "dataset_sha256": hashlib.sha256(dataset_path.read_bytes()).hexdigest(),
        "rows": int(len(X)), "classes": sorted(y.unique().tolist()),
        "test_accuracy": round(float(accuracy_score(y_te, pred)), 4),
        "test_macro_f1": round(float(f1_score(y_te, pred, average="macro")), 4),
        # The app shows 6 options, so "is the right crop among the 6 shown" is the accuracy that matters to farmers.
        "test_top3_accuracy": topk(3),
        "test_top6_accuracy": topk(6),
        "cv5_accuracy_mean": round(float(cv.mean()), 4), "cv5_accuracy_std": round(float(cv.std()), 4),
        "report": classification_report(y_te, pred, output_dict=True),
        "feature_importance": dict(zip(FEATURES, np.round(pipe.named_steps["rf"].feature_importances_, 4).tolist())),
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    version = f"rf-{metrics['dataset_sha256'][:8]}-{metrics['trained_at'][:10]}"
    joblib.dump({"pipeline": pipe, "features": FEATURES, "version": version}, out_dir / MODEL_FILENAME)
    (out_dir / METRICS_FILENAME).write_text(json.dumps(metrics, indent=2))
    metrics["version"] = version
    return metrics


@lru_cache
def _load(model_path: str) -> dict:
    p = Path(model_path)
    if not p.exists():
        raise ModelNotAvailable(
            "Crop model not trained yet. Place the Kaggle dataset and run: python scripts/train_crop_model.py"
        )
    return joblib.load(p)


def predict_top(model_path: Path, features: dict, k: int = 6) -> tuple[list[dict], str]:
    bundle = _load(str(model_path))
    row = pd.DataFrame([[features.get(f) for f in FEATURES]], columns=FEATURES, dtype=float)
    proba = bundle["pipeline"].predict_proba(row)[0]
    classes = bundle["pipeline"].classes_
    order = np.argsort(proba)[::-1][:k]
    return [{"crop": str(classes[i]), "probability": round(float(proba[i]), 4)} for i in order], bundle["version"]


def clear_cache():
    _load.cache_clear()
