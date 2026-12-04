"""Soil nutrient estimate: Random Forest regression of N, P, K and pH from location (state) and soil type.

Farmers rarely have a soil test, so the crop screen fills N, P, K and pH from this model the way it
fills temperature and humidity from the weather. Trained on the `state` and `soil_type` columns of
datasets/crop_recommendation/Crop_recommendation.csv (8,675 rows, 29 states, 8 soil types).
The estimate is a typical value for that state and soil, not a field measurement: the app labels it
and keeps the fields editable, and recommends a Soil Health Card test.
"""
import hashlib
import json
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import KFold, cross_val_predict, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

FEATURES = ["state", "soil_type"]
TARGETS = ["N", "P", "K", "ph"]
# Valid ranges; rows outside them are dropped as entry errors (preprocessing filter).
RANGES = {"N": (0, 300), "P": (0, 300), "K": (0, 300), "ph": (3.5, 10)}
DATASET_RELPATH = Path("crop_recommendation") / "Crop_recommendation.csv"
MODEL_FILENAME = "soil_npk_rf.joblib"
METRICS_FILENAME = "soil_npk_rf_metrics.json"
# App soil names -> dataset soil names. Sandy soils map to the dataset's Arid class, clay loam to Alluvial.
APP_TO_DATASET_SOIL = {"red": "red", "black": "black", "alluvial": "alluvial", "laterite": "laterite",
                       "sandy": "arid", "clay_loam": "alluvial"}


class ModelNotAvailable(RuntimeError):
    pass


def _norm(s: pd.Series) -> pd.Series:
    return s.fillna("unknown").astype(str).str.strip().str.lower().str.replace(r"\s+", " ", regex=True)


def load_dataset(path: Path) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    if not path.exists():
        raise FileNotFoundError(f"Dataset not found at {path}.")
    df = pd.read_csv(path)
    missing = [c for c in FEATURES + TARGETS if c not in df.columns]
    if missing:
        raise ValueError(f"Dataset is missing columns {missing}; the NPK model needs {FEATURES + TARGETS}.")
    report = {"rows_raw": int(len(df))}
    df = df[FEATURES + TARGETS].copy()
    df[TARGETS] = df[TARGETS].apply(pd.to_numeric, errors="coerce")  # e.g. P = " v" becomes NaN
    report["non_numeric_dropped"] = int(df[TARGETS].isna().any(axis=1).sum())
    df = df.dropna(subset=TARGETS)
    ok = np.logical_and.reduce([df[c].between(*RANGES[c]) for c in TARGETS])
    report["out_of_range_dropped"] = int((~ok).sum())
    df = df[ok]
    for c in FEATURES:
        df[c] = _norm(df[c])
    report["rows_used"] = int(len(df))
    return df[FEATURES], df[TARGETS], report


def build_pipeline(seed: int = 42) -> Pipeline:
    return Pipeline([
        ("encode", ColumnTransformer([("cat", OneHotEncoder(handle_unknown="ignore"), FEATURES)])),
        ("rf", RandomForestRegressor(n_estimators=200, min_samples_leaf=5, random_state=seed, n_jobs=-1)),
    ])


def train(dataset_path: Path, out_dir: Path, seed: int = 42) -> dict:
    X, y, report = load_dataset(dataset_path)
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, random_state=seed)
    pipe = build_pipeline(seed).fit(X_tr, y_tr)
    pred = pd.DataFrame(pipe.predict(X_te), columns=TARGETS, index=y_te.index)
    cv = pd.DataFrame(cross_val_predict(build_pipeline(seed), X, y, cv=KFold(5, shuffle=True, random_state=seed)),
                      columns=TARGETS, index=y.index)
    metrics = {
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "dataset": dataset_path.name,
        "dataset_sha256": hashlib.sha256(dataset_path.read_bytes()).hexdigest(),
        "preprocessing": report,
        "states": sorted(X["state"].unique().tolist()), "soil_types": sorted(X["soil_type"].unique().tolist()),
        "test": {t: {"r2": round(float(r2_score(y_te[t], pred[t])), 4), "mae": round(float(mean_absolute_error(y_te[t], pred[t])), 2)} for t in TARGETS},
        "cv5": {t: {"r2": round(float(r2_score(y[t], cv[t])), 4), "mae": round(float(mean_absolute_error(y[t], cv[t])), 2)} for t in TARGETS},
        "target_std": {t: round(float(y[t].std()), 2) for t in TARGETS},
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    version = f"npk-rf-{metrics['dataset_sha256'][:8]}-{metrics['trained_at'][:10]}"
    joblib.dump({"pipeline": pipe, "version": version, "mae": {t: metrics["cv5"][t]["mae"] for t in TARGETS},
                 "states": metrics["states"]}, out_dir / MODEL_FILENAME)
    (out_dir / METRICS_FILENAME).write_text(json.dumps(metrics, indent=2))
    metrics["version"] = version
    return metrics


@lru_cache
def _load(model_path: str) -> dict:
    if not Path(model_path).exists():
        raise ModelNotAvailable("Soil nutrient model not trained yet. Run: python scripts/train_soil_model.py")
    return joblib.load(model_path)


def estimate(model_path: Path, state: str | None, soil_type: str | None) -> dict:
    """Typical N, P, K (kg/ha, dataset scale) and pH for a state and soil type, with +/- typical error."""
    bundle = _load(str(model_path))
    soil = APP_TO_DATASET_SOIL.get((soil_type or "").lower(), (soil_type or "unknown").lower())
    state_n = _norm(pd.Series([state or "Tamil Nadu"]))[0]
    row = pd.DataFrame([{"state": state_n, "soil_type": soil}])
    vals = dict(zip(TARGETS, bundle["pipeline"].predict(row)[0]))
    return {
        "nitrogen": round(float(vals["N"])), "phosphorus": round(float(vals["P"])), "potassium": round(float(vals["K"])),
        "ph": round(float(vals["ph"]), 1),
        "typical_error": {"nitrogen": round(bundle["mae"]["N"]), "phosphorus": round(bundle["mae"]["P"]),
                          "potassium": round(bundle["mae"]["K"]), "ph": round(bundle["mae"]["ph"], 1)},
        "based_on": {"state": state or "Tamil Nadu", "soil_type": soil_type, "state_known": state_n in bundle["states"]},
        "model_version": bundle["version"],
    }


def clear_cache():
    _load.cache_clear()
