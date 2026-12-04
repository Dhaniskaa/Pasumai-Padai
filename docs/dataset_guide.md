# Dataset guide

The full guide lives next to the data: [datasets/README.md](../datasets/README.md). It lists, for each dataset, where to download it, the exact path and filename the code expects, the required columns or folder layout, the preprocessing the pipeline applies, and the command to train and evaluate.

| Dataset | Path the code reads | Needed for |
|---|---|---|
| Kaggle Crop Recommendation | `datasets/crop_recommendation/Crop_recommendation.csv` | Crop AI |
| PlantVillage (color) | `datasets/plantvillage/color/<Class>/` | Disease detection |
| PlantDoc (optional) | `datasets/plantdoc/test/<Class>/` + a mapping JSON | Field-photo evaluation |
| Verified facilities / markets (optional) | any CSV you pass to `scripts/import_facilities.py` | Nearby storage and markets |

Knowledge that is not a training dataset (crop seasons, FAO water needs and Kc values, safe grain moisture, scheme details, transport rate assumptions) lives in `backend/app/knowledge/*.json`, each file with a `_meta` block naming its source or marking values as estimates. Edit those files to update the knowledge; the API reloads them on restart.
