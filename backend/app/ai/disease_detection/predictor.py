"""MobileNetV2 leaf classifier (trained by scripts/train_disease_model.py on PlantVillage).

Never forces a label: low-confidence or ambiguous results come back as 'uncertain'.
"""
import io
import json
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, UnidentifiedImageError

from app.services import knowledge

IMG_SIZE = 224
MODEL_DIR = "disease"
MODEL_FILE = "mobilenetv2_plantvillage.keras"
LABELS_FILE = "labels.json"
CONFIDENT = 0.70   # top-1 probability needed to report a disease
MARGIN = 0.20      # top-1 must beat top-2 by this much
MAX_BYTES = 8 * 1024 * 1024


class ModelNotAvailable(RuntimeError):
    pass


class InvalidImage(ValueError):
    pass


def preprocess(data: bytes) -> np.ndarray:
    if len(data) > MAX_BYTES:
        raise InvalidImage("Image is larger than 8 MB.")
    try:
        img = Image.open(io.BytesIO(data))
        img.verify()
        img = Image.open(io.BytesIO(data)).convert("RGB")
    except (UnidentifiedImageError, OSError):
        raise InvalidImage("File is not a readable image (use JPG or PNG).")
    if min(img.size) < 64:
        raise InvalidImage("Image is too small; take a closer photo of one leaf.")
    img = img.resize((IMG_SIZE, IMG_SIZE), Image.Resampling.BILINEAR)
    arr = np.asarray(img, dtype=np.float32)[None, ...]
    return arr / 127.5 - 1.0  # MobileNetV2 preprocess_input


@lru_cache
def _load(models_dir: str):
    d = Path(models_dir) / MODEL_DIR
    if not (d / MODEL_FILE).exists():
        raise ModelNotAvailable(
            "Disease model not trained yet. Place PlantVillage in datasets/plantvillage and run "
            "python scripts/train_disease_model.py (needs requirements-ml.txt)."
        )
    try:
        import tensorflow as tf  # heavy, optional dependency
    except ImportError:
        raise ModelNotAvailable("TensorFlow is not installed on the server. pip install -r requirements-ml.txt")
    model = tf.keras.models.load_model(d / MODEL_FILE)
    labels = json.loads((d / LABELS_FILE).read_text())
    return model, labels


def classify(models_dir: Path, data: bytes) -> dict:
    x = preprocess(data)
    model, labels = _load(str(models_dir))
    proba = model.predict(x, verbose=0)[0]
    order = np.argsort(proba)[::-1][:3]
    top = [{"label": labels[i], "probability": round(float(proba[i]), 4)} for i in order]
    confident = top[0]["probability"] >= CONFIDENT and top[0]["probability"] - top[1]["probability"] >= MARGIN
    return {"status": "confident" if confident else "uncertain", "top": top}


def explain(result: dict, lang: str) -> dict:
    kb = knowledge.load("diseases")
    out = {"status": result["status"], "top": result["top"],
           "next_steps": kb[f"next_steps_{lang}"] if f"next_steps_{lang}" in kb else kb["next_steps_en"]}
    for t in out["top"]:
        info = kb["classes"].get(t["label"], {})
        t["crop"] = knowledge.pick(info, "crop", lang) if info else None
        t["disease"] = knowledge.pick(info, "disease", lang) if info else t["label"]
    if result["status"] == "uncertain":
        out["message"] = {
            "en": "The model is not sure about this image. It may be a crop or problem it was not trained on, or the photo is unclear. Try a clear photo of one leaf in daylight, or show it to your Agricultural Officer.",
            "ta": "இந்தப் படத்தைப் பற்றி மாடலுக்கு உறுதியில்லை. பகல் வெளிச்சத்தில் ஒரு இலையின் தெளிவான படம் எடுக்கவும் அல்லது வேளாண் அலுவலரிடம் காட்டவும்.",
        }[lang]
        return out
    info = kb["classes"].get(result["top"][0]["label"])
    if info is None:
        out["status"] = "uncertain"
        out["message"] = "No verified treatment information for this class."
        return out
    kind = kb["kinds"][info["kind"]]
    out["result"] = {
        "crop": knowledge.pick(info, "crop", lang),
        "disease": knowledge.pick(info, "disease", lang),
        "healthy": info["kind"] == "healthy",
        "kind": info["kind"],
        "symptoms": info["symptoms_en"],
        "prevention": kind[f"prevention_{lang}"] if f"prevention_{lang}" in kind else kind["prevention_en"],
        "treatment_policy": kb["_meta"]["policy"],
        "references": kb["_meta"]["references"],
    }
    return out
