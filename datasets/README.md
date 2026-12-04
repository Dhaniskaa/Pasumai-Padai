# Datasets

The repository bundles `crop_recommendation/Crop_recommendation.csv` (crop and soil models) and the synthetic `budget/crop_budget.csv`, so `start.ps1` / `start.sh` can train every tabular model on first run. PlantVillage images are not bundled. Download the datasets yourself and place them exactly as below. Nothing in the app pretends a model was trained when the files are missing: the crop and disease endpoints return `503` with these instructions instead.

## 1. Crop Recommendation (required for Crop AI)

| | |
|---|---|
| Source | Kaggle, "Crop Recommendation Dataset" by Atharva Ingle (`atharvaingle/crop-recommendation-dataset`) |
| File | `Crop_recommendation.csv` |
| Place at | `datasets/crop_recommendation/Crop_recommendation.csv` |
| Rows | about 2,200 (100 per crop, 22 crops) |
| License | as stated on the Kaggle page; check before redistribution |

Expected columns (case-sensitive):

| Column | Meaning | Unit |
|---|---|---|
| `N` | Nitrogen ratio in soil | kg/ha (dataset scale) |
| `P` | Phosphorus ratio | kg/ha |
| `K` | Potassium ratio | kg/ha |
| `temperature` | Air temperature | °C |
| `humidity` | Relative humidity | % |
| `ph` | Soil pH | 0–14 |
| `rainfall` | Rainfall | mm |
| `label` | Crop name (22 classes: rice, maize, chickpea, kidneybeans, pigeonpeas, mothbeans, mungbean, blackgram, lentil, pomegranate, banana, mango, grapes, watermelon, muskmelon, apple, orange, papaya, coconut, cotton, jute, coffee) |

Preprocessing (in `backend/app/ai/crop_recommendation/pipeline.py`):
1. Keep the 7 feature columns plus `label`; drop rows without a label.
2. Coerce features to numbers; lower-case and trim labels.
3. `SimpleImputer(median)` fills missing values, so farmers can skip unknown soil tests at prediction time. The API reports which inputs were imputed.
4. `RandomForestClassifier(n_estimators=300, class_weight="balanced")`.
5. Stratified 80/20 split for the held-out test score, plus 5-fold stratified cross-validation.

Train and evaluate:

```powershell
python scripts/train_crop_model.py
python scripts/evaluate_models.py crop
```

## 1b. Soil nutrients (same CSV, for the N-P-K autofill)

The bundled `Crop_recommendation.csv` (8,675 rows) also has `state` (29 Indian states) and `soil_type` (Alluvial, Red, Black, Laterite, Mountain, Arid, Saline, Peaty) columns. `backend/app/ai/soil_nutrients/pipeline.py` trains a multi-output `RandomForestRegressor` on them to predict `N`, `P`, `K` and `ph`:

1. Coerce the targets to numbers; drop rows with non-numeric values (1 row: `P = " v"`) and values outside N/P/K 0–300, pH 3.5–10.
2. Lower-case and trim `state` and `soil_type`; one-hot encode (unknown categories ignored).
3. `RandomForestRegressor(n_estimators=200, min_samples_leaf=5)`, 80/20 split plus 5-fold CV.

App soil types map to the dataset's: red, black, alluvial, laterite as-is; sandy → Arid; clay loam → Alluvial.

```powershell
python scripts/train_soil_model.py
```

## 2. Crop budget (SYNTHETIC, for the budget Random Forest)

The farmer does not type a budget. AgriMate calculates it per crop from the land the farmer already described.

| | |
|---|---|
| File | `datasets/budget/crop_budget.csv` |
| Written by | `python scripts/generate_budget_dataset.py` (seed 42, 8,000 rows, 23 crops) |
| Status | **Synthetic.** Built from the `cost_per_acre_inr` estimates in `backend/app/knowledge/crops_tn.json` plus the cost-head shares and modifiers listed in the script. Not survey data |
| Replace with | Directorate of Economics and Statistics "Cost of Cultivation of Principal Crops" plot data, or TNAU cost figures, in the same columns |

| Column | Meaning |
|---|---|
| `crop` | crop key (same as the crop model labels) |
| `area_acres` | land used for the crop |
| `soil_type` | red / black / alluvial / laterite / sandy / clay_loam / unknown |
| `soil_quality` | good / average / poor / unknown |
| `water_source` | borewell / open_well / canal / tank / river / rainfed |
| `irrigation_method` | flood / furrow / sprinkler / drip / unknown |
| `has_tractor` | yes / no / unknown |
| `seed_inr`, `fertilizer_inr`, `labour_inr`, `irrigation_inr`, `plant_protection_inr`, `machinery_inr` | cost per acre by head (training targets) |
| `cost_per_acre_inr` | sum of the six heads |
| `total_budget_inr` | `cost_per_acre_inr` x `area_acres` |

Preprocessing (`backend/app/ai/budget/pipeline.py`): drop duplicates and rows missing a target, clip negative costs to 0, missing categories become `unknown`, area clipped to 0.1–100 acres (missing = 1), one-hot encoding. Model: `RandomForestRegressor(n_estimators=200, min_samples_leaf=3)`, one multi-output forest for the six heads, stratified 80/20 split by crop plus 5-fold CV. Budget = predicted per-acre heads x area; the 10th–90th percentile of the individual trees gives the range shown to the farmer.

```powershell
python scripts/generate_budget_dataset.py
python scripts/train_budget_model.py
```

## 3. PlantVillage (required for disease detection)

| | |
|---|---|
| Source | PlantVillage dataset (Hughes & Salathé 2015). Kaggle mirror: `abdallahalidev/plantvillage-dataset` |
| Use | the `color` folder (38 class sub-folders such as `Tomato___Early_blight`) |
| Place at | `datasets/plantvillage/color/<ClassName>/*.jpg` |
| License | CC BY-SA 3.0 per the original publication; check the mirror's page |

Folder names must match the keys in `backend/app/knowledge/diseases.json` (the PlantVillage originals). Train:

```powershell
pip install -r backend/requirements-ml.txt
python scripts/train_disease_model.py --epochs 5 --fine-tune-epochs 3
```

Preprocessing: resize to 224 x 224, MobileNetV2 scaling to [-1, 1], training-time flips, rotation, zoom and brightness augmentation, 80/20 split with seed 42.

## 4. PlantDoc (optional, field-photo evaluation)

PlantVillage photos are taken on plain backgrounds, so lab accuracy overstates field accuracy. PlantDoc (Singh et al. 2020, `pratikkayal/PlantDoc-Dataset` on GitHub, CC BY 4.0) has real field photos. Put its `test` folders under `datasets/plantdoc/test/`, write a JSON map from PlantDoc folder names to PlantVillage class names for the overlapping classes, then:

```powershell
python scripts/evaluate_models.py disease --plantdoc datasets/plantdoc/test --map datasets/plantdoc/map.json
```

## 5. Verified storage facilities and markets (optional)

No godown or market is invented. To show nearby facilities, import a CSV built from an official list (for example WDRA-registered warehouses, Tamil Nadu Warehousing Corporation, Agmarknet / eNAM market lists, Uzhavar Sandhai list):

```
name,latitude,longitude,source,district,verified_on,operator,capacity_tonnes,contact
```

```powershell
python scripts/import_facilities.py storage datasets/facilities/storage.csv
python scripts/import_facilities.py markets datasets/facilities/markets.csv
```

Rows without a `source` are rejected.
