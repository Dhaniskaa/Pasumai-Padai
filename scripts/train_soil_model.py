"""Train the soil nutrient Random Forest (state + soil type -> N, P, K, pH).

Usage (from the repository root):
    python scripts/train_soil_model.py [--dataset datasets/crop_recommendation/Crop_recommendation.csv]
Writes models/soil_npk_rf.joblib and models/soil_npk_rf_metrics.json.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.ai.soil_nutrients import pipeline  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", type=Path, default=ROOT / "datasets" / pipeline.DATASET_RELPATH)
    ap.add_argument("--out", type=Path, default=ROOT / "models")
    args = ap.parse_args()
    try:
        m = pipeline.train(args.dataset, args.out)
    except (FileNotFoundError, ValueError) as e:
        sys.exit(f"ERROR: {e}")
    print(json.dumps({k: m[k] for k in ("version", "preprocessing", "cv5", "target_std")}, indent=2))
    print(f"Saved model to {args.out / pipeline.MODEL_FILENAME}")


if __name__ == "__main__":
    main()
