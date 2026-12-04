# Models

Trained model files are written here by the training scripts. None are committed or shipped.

| File | Written by | Used by |
|---|---|---|
| `crop_rf.joblib` | `scripts/train_crop_model.py` | `POST /api/crops/recommend` |
| `crop_rf_metrics.json` | same | held-out accuracy, macro F1, 5-fold CV, feature importance |
| `budget_rf.joblib` | `scripts/train_budget_model.py` | crop budget shown on `POST /api/crops/recommend` |
| `budget_rf_metrics.json` | same | held-out R², MAE, MAPE per acre, 5-fold CV, feature importance (synthetic data) |
| `soil_npk_rf.joblib` | `scripts/train_soil_model.py` | `GET /api/crops/soil-estimate`, missing soil values in `POST /api/crops/recommend` |
| `soil_npk_rf_metrics.json` | same | preprocessing counts, held-out and 5-fold CV R² / MAE for N, P, K, pH |
| `disease/mobilenetv2_plantvillage.keras` | `scripts/train_disease_model.py` | `POST /api/disease/detect` |
| `disease/labels.json` | same | class order for the softmax output |
| `disease/metrics.json` | same | validation accuracy (PlantVillage split) |

`GET /api/health` reports whether each model file is present.

## Pretrained weights and licenses

| Component | Source | License |
|---|---|---|
| MobileNetV2 ImageNet weights | Keras Applications (downloaded by TensorFlow on first training run) | Apache 2.0 (TensorFlow/Keras); ImageNet weights per Keras Applications terms |
| Random Forest | trained locally with scikit-learn | BSD-3-Clause (scikit-learn) |
| Claude (assistant) | Anthropic Messages API, model set by `ANTHROPIC_MODEL` | Anthropic commercial terms |

## Confidence handling

The disease classifier reports `uncertain` unless the top class has probability >= 0.70 **and** beats the second class by >= 0.20 (`backend/app/ai/disease_detection/predictor.py`). Uncertain results show no treatment, only next steps. Tune these thresholds after you measure field accuracy on PlantDoc.
