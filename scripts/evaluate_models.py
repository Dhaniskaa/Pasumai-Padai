"""Evaluate trained models.

    python scripts/evaluate_models.py crop                    # re-scores the crop model on the full dataset + prints saved test metrics
    python scripts/evaluate_models.py disease --plantdoc DIR  # field-photo check on PlantDoc folders matching PlantVillage class names

PlantDoc folder names differ from PlantVillage; pass --map mapping.json ({"PlantDocFolder": "PlantVillage___Class"}).
Only mapped folders are scored, and the uncertain rate is reported separately (uncertain is not counted as correct).
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def eval_crop(args):
    from sklearn.metrics import accuracy_score

    from app.ai.crop_recommendation import pipeline
    model_path = ROOT / "models" / pipeline.MODEL_FILENAME
    metrics_path = ROOT / "models" / pipeline.METRICS_FILENAME
    if not model_path.exists():
        sys.exit("ERROR: no crop model. Run scripts/train_crop_model.py first.")
    saved = json.loads(metrics_path.read_text())
    print("Held-out test metrics (from training):", {k: saved[k] for k in ("test_accuracy", "test_macro_f1", "cv5_accuracy_mean")})
    X, y = pipeline.load_dataset(ROOT / "datasets" / pipeline.DATASET_RELPATH)
    import joblib
    pipe = joblib.load(model_path)["pipeline"]
    print("Full-dataset accuracy (includes training rows, optimistic):", round(accuracy_score(y, pipe.predict(X)), 4))
    low = X.copy()
    low[["N", "P", "K"]] = None
    print("Accuracy when N, P, K are unknown (imputed):", round(accuracy_score(y, pipe.predict(low)), 4))


def eval_disease(args):
    from app.ai.disease_detection import predictor
    if not args.plantdoc or not args.map:
        sys.exit("ERROR: pass --plantdoc DIR and --map mapping.json")
    mapping = json.loads(Path(args.map).read_text())
    total = correct = uncertain = 0
    for folder, label in mapping.items():
        for img in sorted((Path(args.plantdoc) / folder).glob("*.*")):
            try:
                r = predictor.classify(ROOT / "models", img.read_bytes())
            except predictor.InvalidImage:
                continue
            total += 1
            if r["status"] == "uncertain":
                uncertain += 1
            elif r["top"][0]["label"] == label:
                correct += 1
    if not total:
        sys.exit("No images scored.")
    print(json.dumps({"images": total, "confident_correct_rate": round(correct / total, 4),
                      "uncertain_rate": round(uncertain / total, 4)}, indent=2))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("which", choices=["crop", "disease"])
    ap.add_argument("--plantdoc")
    ap.add_argument("--map")
    a = ap.parse_args()
    eval_crop(a) if a.which == "crop" else eval_disease(a)
