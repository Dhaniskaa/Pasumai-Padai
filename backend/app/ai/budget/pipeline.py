"""Crop budget: Random Forest regression of cultivation cost per acre, split into cost heads.

The farmer no longer types a budget. AgriMate calculates it from the crop and the land the farmer
already described (area, soil, water source, irrigation method, tractor). One multi-output
RandomForestRegressor predicts every cost head per acre; the total budget is their sum x area.
The spread of the individual trees gives a low-high range instead of a single falsely exact number.

Dataset: datasets/budget/crop_budget.csv, written by scripts/generate_budget_dataset.py. It is
SYNTHETIC (built from the cost ranges in knowledge/crops_tn.json plus documented assumptions);
replace it with Directorate of Economics and Statistics cost-of-cultivation data before real use.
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
from sklearn.model_selection import KFold, cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

CATEGORICAL = ["crop", "soil_type", "soil_quality", "water_source", "irrigation_method", "has_tractor"]
NUMERIC = ["area_acres"]
FEATURES = CATEGORICAL + NUMERIC
COMPONENTS = ["seed_inr", "fertilizer_inr", "labour_inr", "irrigation_inr", "plant_protection_inr", "machinery_inr"]
DATASET_RELPATH = Path("budget") / "crop_budget.csv"
MODEL_FILENAME = "budget_rf.joblib"
METRICS_FILENAME = "budget_rf_metrics.json"


class ModelNotAvailable(RuntimeError):
    pass


def clean_features(df: pd.DataFrame) -> pd.DataFrame:
    """Same cleaning for training rows and for a farmer's profile at prediction time."""
    out = pd.DataFrame(index=df.index)
    for c in CATEGORICAL:
        col = df[c] if c in df else pd.Series([None] * len(df), index=df.index)
        if c == "has_tractor":  # profile stores a bool; the CSV stores yes/no/unknown
            col = col.map(lambda v: "yes" if v is True else "no" if v is False else v)
        out[c] = col.fillna("unknown").astype(str).str.strip().str.lower().replace("", "unknown")
    area = pd.to_numeric(df["area_acres"], errors="coerce") if "area_acres" in df else pd.Series(np.nan, index=df.index)
    out["area_acres"] = area.fillna(1.0).clip(0.1, 100)
    return out


def load_dataset(path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    if not path.exists():
        raise FileNotFoundError(f"Dataset not found at {path}. Run: python scripts/generate_budget_dataset.py")
    df = pd.read_csv(path)
    missing = [c for c in FEATURES + COMPONENTS if c not in df.columns]
    if missing:
        raise ValueError(f"Dataset is missing columns {missing}.")
    df = df.dropna(subset=COMPONENTS + ["crop"]).drop_duplicates()
    y = df[COMPONENTS].apply(pd.to_numeric, errors="coerce").clip(lower=0)
    keep = y.notna().all(axis=1)
    return clean_features(df[keep]), y[keep]


def build_pipeline(seed: int = 42) -> Pipeline:
    return Pipeline([
        ("encode", ColumnTransformer([("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL)], remainder="passthrough")),
        ("rf", RandomForestRegressor(n_estimators=200, min_samples_leaf=3, random_state=seed, n_jobs=-1)),
    ])


def train(dataset_path: Path, out_dir: Path, seed: int = 42) -> dict:
    X, y = load_dataset(dataset_path)
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, random_state=seed, stratify=X["crop"])
    pipe = build_pipeline(seed).fit(X_tr, y_tr)
    pred = pd.DataFrame(pipe.predict(X_te), columns=COMPONENTS, index=y_te.index)
    true_total, pred_total = y_te.sum(axis=1), pred.sum(axis=1)
    cv = cross_val_score(build_pipeline(seed), X, y, cv=KFold(5, shuffle=True, random_state=seed), scoring="r2", n_jobs=-1)
    names = pipe.named_steps["encode"].get_feature_names_out()
    importance = {f: 0.0 for f in FEATURES}
    for n, v in zip(names, pipe.named_steps["rf"].feature_importances_):
        importance[next(f for f in FEATURES if f in n)] += float(v)
    metrics = {
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "dataset": dataset_path.name,
        "dataset_sha256": hashlib.sha256(dataset_path.read_bytes()).hexdigest(),
        "synthetic_dataset": True,
        "rows": int(len(X)), "crops": sorted(X["crop"].unique().tolist()),
        "test_r2_cost_per_acre": round(float(r2_score(true_total, pred_total)), 4),
        "test_mae_cost_per_acre_inr": round(float(mean_absolute_error(true_total, pred_total))),
        "test_mape_pct": round(float((abs(true_total - pred_total) / true_total).mean() * 100), 2),
        "test_r2_per_component": {c: round(float(r2_score(y_te[c], pred[c])), 4) for c in COMPONENTS},
        "cv5_r2_components_mean": round(float(cv.mean()), 4), "cv5_r2_components_std": round(float(cv.std()), 4),
        "feature_importance": {k: round(v, 4) for k, v in sorted(importance.items(), key=lambda kv: -kv[1])},
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    version = f"budget-rf-{metrics['dataset_sha256'][:8]}-{metrics['trained_at'][:10]}"
    joblib.dump({"pipeline": pipe, "features": FEATURES, "components": COMPONENTS, "version": version}, out_dir / MODEL_FILENAME)
    (out_dir / METRICS_FILENAME).write_text(json.dumps(metrics, indent=2))
    metrics["version"] = version
    return metrics


@lru_cache
def _load(model_path: str) -> dict:
    if not Path(model_path).exists():
        raise ModelNotAvailable("Budget model not trained yet. Run: python scripts/train_budget_model.py")
    return joblib.load(model_path)


def estimate(model_path: Path, crop: str, land: dict) -> dict:
    """Budget for one crop on the farmer's land. `land` is the profile dict (missing values allowed)."""
    bundle = _load(str(model_path))
    pipe = bundle["pipeline"]
    row = clean_features(pd.DataFrame([{**{f: land.get(f) for f in FEATURES}, "crop": crop}]))
    area = float(row["area_acres"].iloc[0])
    per_acre = dict(zip(bundle["components"], pipe.predict(row)[0]))
    # Each tree's total gives the uncertainty band; 10th-90th percentile is shown as the range.
    enc = pipe.named_steps["encode"].transform(row)
    tree_totals = [t.predict(enc)[0].sum() for t in pipe.named_steps["rf"].estimators_]
    lo, hi = np.percentile(tree_totals, [10, 90])
    r100 = lambda v: int(round(v / 100.0) * 100)  # noqa: E731
    return {
        "crop": crop,
        "area_acres": area,
        "per_acre_inr": r100(sum(per_acre.values())),
        "total_inr": r100(sum(per_acre.values()) * area),
        "range_inr": [r100(lo * area), r100(hi * area)],
        "breakdown_inr": {k.removesuffix("_inr"): r100(v * area) for k, v in per_acre.items()},
        "model_version": bundle["version"],
    }


def clear_cache():
    _load.cache_clear()
