"""Train the Random Forest crop recommender on the Kaggle Crop Recommendation dataset.

Usage (from the repository root):
    python scripts/train_crop_model.py [--dataset datasets/crop_recommendation/Crop_recommendation.csv]
Writes models/crop_rf.joblib and models/crop_rf_metrics.json.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.ai.crop_recommendation import pipeline  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", type=Path, default=ROOT / "datasets" / pipeline.DATASET_RELPATH)
    ap.add_argument("--out", type=Path, default=ROOT / "models")
    args = ap.parse_args()
    try:
        m = pipeline.train(args.dataset, args.out)
    except (FileNotFoundError, ValueError) as e:
        sys.exit(f"ERROR: {e}")
    print(json.dumps({k: m[k] for k in ("version", "rows", "test_accuracy", "test_top3_accuracy", "test_top6_accuracy", "test_macro_f1", "cv5_accuracy_mean", "cv5_accuracy_std")}, indent=2))
    print(f"Saved model to {args.out / pipeline.MODEL_FILENAME}")


if __name__ == "__main__":
    main()
