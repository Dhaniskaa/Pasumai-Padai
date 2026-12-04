# AgriMate AI

**Smart Farming. Smarter Decisions. Sustainable Future.**

An Android-first farming companion for Tamil Nadu, in Tamil and English: crop choice, leaf disease check, daily plan, water planning, safe grain storage, transport costs, government schemes, sustainable practices and cattle records, with a voice assistant.

- Frontend: HTML, CSS, vanilla JS (`frontend/www`), packaged with Capacitor 9 (`frontend/android`, package `com.agrimate.ai`)
- Backend: FastAPI, Pydantic, SQLAlchemy 2, Alembic, PostgreSQL 17 (`backend/`)
- AI: scikit-learn Random Forest (crop choice, and crop budget from land and soil), TensorFlow/Keras MobileNetV2 (disease), Claude via the Anthropic API with retrieval over a verified knowledge base (assistant)
- Data: Open-Meteo forecast and geocoding

## Run on localhost and share it over HTTPS

**1. Start the app on your PC** (full first-time setup with PostgreSQL in [docs/setup.md](docs/setup.md)):

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
alembic upgrade head
uvicorn app.main:app --port 8000
```

Open http://localhost:8000. The FastAPI server serves the web app and the API (`/api/...`) on the same port.

**2. Give remote users an HTTPS link** with a Cloudflare quick tunnel (free, no account):

```powershell
winget install --id Cloudflare.cloudflared
```

```powershell
cloudflared tunnel --url http://localhost:8000
```

`cloudflared` prints a link like `https://random-words.trycloudflare.com`. Anyone can open that link in a browser and use the app. It works while your PC, the server and the tunnel stay running. The link changes every time you restart the tunnel.

- **Android app:** open Profile > Server address and enter the `https://….trycloudflare.com` link.
- **Security:** anyone who has the link can reach your server. Set a strong `JWT_SECRET` in `backend/.env`, never share `.env`, and stop the tunnel (Ctrl+C) when the demo ends.

Start here: [docs/setup.md](docs/setup.md) · [docs/dataset_guide.md](docs/dataset_guide.md) · [docs/api_documentation.md](docs/api_documentation.md) · [docs/architecture.md](docs/architecture.md) · [docs/demo_guide.md](docs/demo_guide.md)

## Status (tested 2026-12-04)

| Feature | Status | How it was checked |
|---|---|---|
| PostgreSQL schema (22 tables), Alembic migration | Working | `alembic upgrade head` on PostgreSQL 17 |
| Auth (JWT), onboarding, profile save/edit, GPS / village search | Working | API tests + full onboarding in the browser; data verified in PostgreSQL |
| Crop recommendation (Random Forest) | Working; **trained model is weak** (held-out accuracy 0.19 on the 8,675-row CSV in `datasets/crop_recommendation/`) | Returns 3 best matches plus every other crop that still suits the soil and climate; retrain on a cleaner dataset with `scripts/train_crop_model.py` |
| Crop budget (Random Forest regressor) | Working; **trained on synthetic data** (`datasets/budget/crop_budget.csv`) | The farmer never types a budget. Each suggested crop shows the budget needed for the farmer's land: total, likely range, and a split by seed, fertilizer, labour, irrigation, plant protection and machinery. Unit tests + browser |
| Disease detection (validation, preprocessing, uncertain handling, treatment lookup) | **Code complete, model not trained** | Preprocessing and result logic tested; needs PlantVillage + `requirements-ml.txt` + `scripts/train_disease_model.py`. TensorFlow not installed in the test environment |
| AI assistant, text and voice transcript | Offline mode tested; **live Claude call not tested** (no API key in this environment) | Offline answers in Tamil and English verified; add `ANTHROPIC_API_KEY` to test the LLM path |
| Voice input / spoken answers | Implemented; **not tested on a phone** | Browser shows mic ready (Web Speech API); Android uses community speech plugins |
| Weather (Open-Meteo) + alerts | Working | Live forecast for Melur, Madurai shown on Home |
| Irrigation advisor (FAO-56 Kc x ET0) | Working | Unit tests with hand-checked numbers + browser |
| Grain storage risk and recommendations | Working | Unit + API tests + browser |
| Nearby storage / markets | Working, **no data bundled** | Shows empty state until you import an official list |
| Transport estimates + request text | Working (estimates only, no provider) | API test + browser with live geocoding |
| Government schemes + eligibility | Working; **entries not re-verified** (`last_verified` null) | API tests + browser |
| Daily schedule, task completion, rain flags | Working | API tests + browser |
| Sustainable farming | Working | API test + browser |
| Cattle records, reminders, milk | Working | API tests incl. cross-user isolation + browser |
| Android debug APK | See the build note in the final report | Gradle 9.8.2, SDK platform 37 |

Tests: `cd backend; python -m pytest -q` (30 tests; the API tests need PostgreSQL).

## What is never invented

Weather (no data → no number), godown or market locations, transport providers, scheme amounts or eligibility, pesticide names or doses, veterinary diagnoses, model accuracy. Costs are labelled estimates with their assumption files in `backend/app/knowledge/`.

## Layout

```
backend/   FastAPI app (app/), alembic/, tests/, requirements*.txt, .env.example
frontend/  www/ (the app), android/ (Capacitor project), capacitor.config.json, assets/ (icon, splash)
datasets/  you add Kaggle / PlantVillage data here; budget/crop_budget.csv is generated (see README inside)
models/    trained models are written here
scripts/   train_crop_model.py, generate_budget_dataset.py, train_budget_model.py, train_disease_model.py, evaluate_models.py, import_facilities.py
docs/      setup, datasets, API, architecture, demo
```

The web app's screens live in `frontend/www/js/screens/` (one module per screen) rather than a `pages/` folder.
