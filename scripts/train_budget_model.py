"""Train the Random Forest crop budget model.

Usage (from the repository root):
    python scripts/generate_budget_dataset.py      # once, writes datasets/budget/crop_budget.csv
    python scripts/train_budget_model.py [--dataset datasets/budget/crop_budget.csv]
Writes models/budget_rf.joblib and models/budget_rf_metrics.json.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.ai.budget import pipeline  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", type=Path, default=ROOT / "datasets" / pipeline.DATASET_RELPATH)
    ap.add_argument("--out", type=Path, default=ROOT / "models")
    args = ap.parse_args()
    try:
        m = pipeline.train(args.dataset, args.out)
    except (FileNotFoundError, ValueError) as e:
        sys.exit(f"ERROR: {e}")
    keys = ("version", "rows", "test_r2_cost_per_acre", "test_mae_cost_per_acre_inr", "test_mape_pct",
            "cv5_r2_components_mean", "feature_importance")
    print(json.dumps({k: m[k] for k in keys}, indent=2))
    print(f"Saved model to {args.out / pipeline.MODEL_FILENAME}")


if __name__ == "__main__":
    main()
