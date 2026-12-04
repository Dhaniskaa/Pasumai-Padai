"""Transfer-learn MobileNetV2 (ImageNet weights) on PlantVillage leaf images.

Requires: pip install -r backend/requirements-ml.txt
Dataset:  datasets/plantvillage/color/<ClassName>/*.jpg  (PlantVillage 'color' folder, 38 classes)
Usage:    python scripts/train_disease_model.py [--data DIR] [--epochs 5] [--fine-tune-epochs 3]
Writes:   models/disease/mobilenetv2_plantvillage.keras, labels.json, metrics.json
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMG = 224


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=ROOT / "datasets" / "plantvillage" / "color")
    ap.add_argument("--out", type=Path, default=ROOT / "models" / "disease")
    ap.add_argument("--epochs", type=int, default=5)
    ap.add_argument("--fine-tune-epochs", type=int, default=3)
    ap.add_argument("--batch", type=int, default=32)
    args = ap.parse_args()
    if not args.data.is_dir() or not any(args.data.iterdir()):
        sys.exit(f"ERROR: PlantVillage not found at {args.data}. See datasets/README.md.")
    try:
        import tensorflow as tf
    except ImportError:
        sys.exit("ERROR: TensorFlow not installed. pip install -r backend/requirements-ml.txt")

    common = dict(validation_split=0.2, seed=42, image_size=(IMG, IMG), batch_size=args.batch, label_mode="categorical")
    train = tf.keras.utils.image_dataset_from_directory(args.data, subset="training", **common)
    val = tf.keras.utils.image_dataset_from_directory(args.data, subset="validation", **common)
    labels = train.class_names
    pre = tf.keras.applications.mobilenet_v2.preprocess_input
    aug = tf.keras.Sequential([tf.keras.layers.RandomFlip("horizontal"), tf.keras.layers.RandomRotation(0.1),
                               tf.keras.layers.RandomZoom(0.1), tf.keras.layers.RandomBrightness(0.15)])
    train = train.map(lambda x, y: (pre(aug(x, training=True)), y)).prefetch(tf.data.AUTOTUNE)
    val = val.map(lambda x, y: (pre(x), y)).prefetch(tf.data.AUTOTUNE)

    base = tf.keras.applications.MobileNetV2(input_shape=(IMG, IMG, 3), include_top=False, weights="imagenet")
    base.trainable = False
    inputs = tf.keras.Input((IMG, IMG, 3))
    x = tf.keras.layers.GlobalAveragePooling2D()(base(inputs, training=False))
    x = tf.keras.layers.Dropout(0.3)(x)
    model = tf.keras.Model(inputs, tf.keras.layers.Dense(len(labels), activation="softmax")(x))
    model.compile(tf.keras.optimizers.Adam(1e-3), "categorical_crossentropy", metrics=["accuracy"])
    model.fit(train, validation_data=val, epochs=args.epochs)

    if args.fine_tune_epochs:
        base.trainable = True
        for layer in base.layers[:-30]:
            layer.trainable = False
        model.compile(tf.keras.optimizers.Adam(1e-5), "categorical_crossentropy", metrics=["accuracy"])
        model.fit(train, validation_data=val, epochs=args.fine_tune_epochs)

    loss, acc = model.evaluate(val)
    args.out.mkdir(parents=True, exist_ok=True)
    model.save(args.out / "mobilenetv2_plantvillage.keras")
    (args.out / "labels.json").write_text(json.dumps(labels, indent=1))
    metrics = {"trained_at": datetime.now(timezone.utc).isoformat(), "classes": len(labels), "val_accuracy": round(acc, 4),
               "val_loss": round(loss, 4), "note": "Validation split is from PlantVillage (lab images); field accuracy is lower. Use scripts/evaluate_models.py --plantdoc for field photos."}
    (args.out / "metrics.json").write_text(json.dumps(metrics, indent=2))
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
