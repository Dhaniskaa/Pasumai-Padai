# AgriMate AI

**Smart Farming. Smarter Decisions. Sustainable Future.**

An Android-first farming companion for Tamil Nadu, in Tamil and English: crop choice, leaf disease check, daily plan, water planning, safe grain storage, transport costs, government schemes, sustainable practices and livestock (profit and manure for the soil), with a voice assistant that also reads photos and documents.

- Frontend: HTML, CSS, vanilla JS (`frontend/www`), packaged with Capacitor 9 (`frontend/android`, package `com.agrimate.ai`)
- Backend: FastAPI, Pydantic, SQLAlchemy 2, Alembic, PostgreSQL 17 (SQLite for the quick start) (`backend/`)
- AI: scikit-learn Random Forests (crop choice; soil N, P, K, pH from location and soil type; crop budget from land and soil), TensorFlow/Keras MobileNetV2 (disease), Claude via the Anthropic API with retrieval over a verified knowledge base (assistant)
- Data: Open-Meteo forecast, rainfall history and geocoding; daily mandi prices from data.gov.in (Agmarknet)

## Open the app (pick one)

### A. In your browser, nothing to install: GitHub Codespaces

[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/Dhaniskaa/Pasumai-Padai?quickstart=1)

1. Click the button and sign in to GitHub (any free account works).
2. Click **Create codespace**. The first start takes about 5 minutes: it installs Python packages and trains the crop, budget and soil models.
3. The app opens in a new tab at an address like `https://<your-codespace>-8000.app.github.dev`. If it does not open, go to the **Ports** tab and click the globe icon next to port **8000**.
4. **To share it with someone else:** in the **Ports** tab, right-click port 8000 > **Port Visibility** > **Public**, then send them the address. They need nothing but a browser. The link works while the codespace is running; GitHub stops idle codespaces after 30 minutes, and reopening the codespace restarts the app.

### B. On your own Windows PC

Install [Python 3.14](https://www.python.org/downloads/) (tick "Add python.exe to PATH") and [Git](https://git-scm.com/download/win), then in PowerShell:

```powershell
git clone https://github.com/Dhaniskaa/Pasumai-Padai.git
```

```powershell
cd Pasumai-Padai; powershell -ExecutionPolicy Bypass -File start.ps1
```

Open **http://localhost:8000**. The first run takes a few minutes (packages + model training); after that it starts in seconds. No PostgreSQL needed: the quick start uses a SQLite file, `agrimate.db`.

- **Phones on the same Wi-Fi:** run `powershell -ExecutionPolicy Bypass -File start.ps1 -Lan`; it prints an address like `http://192.168.1.20:8000`. Open it on the phone, or enter it in the Android app under Profile > Server address. Allow Python through Windows Firewall when asked.

### C. On macOS or Linux

```bash
git clone https://github.com/Dhaniskaa/Pasumai-Padai.git && cd Pasumai-Padai && ./start.sh
```

Open **http://localhost:8000**.

> PostgreSQL production setup, the Android build and model details: [docs/setup.md](docs/setup.md). Add `ANTHROPIC_API_KEY` to `backend/.env` to switch the voice/chat assistant from offline mode to Claude. Add `DATA_GOV_IN_API_KEY` (free key from data.gov.in) for live mandi prices and crop profit. The server downloads the day's prices at startup (about 11 s, every 3 hours) and saves them to `datasets/market/mandi_prices_latest.json`; when data.gov.in does not answer, the app shows the saved prices with their date. Note: data.gov.in does not answer requests sent with the default `python-httpx` User-Agent, so the app sends its own name. Never commit `backend/.env`.

## What the Crop AI screen does

0. **Rainfall and season fill in by themselves.** Expected rainfall = the average rain of the next 90 days over the last 5 years at your location (Open-Meteo historical weather). Season comes from today's date and your state (Tamil Nadu: Kuruvai, Samba, Thaladi, Navarai; other states: Kharif, Rabi, Summer). Both stay editable.
1. **Soil values without a soil test.** N, P, K and pH fill in automatically from the soil Random Forest, using your state (from the profile location) and soil type, the same way temperature and humidity fill in from today's weather. Typical error: ±5 N, ±4 P, ±6 K, ±0.2 pH (5-fold cross-validation, R² 0.88 / 0.72 / 0.81 / 0.93). Edit the boxes if you have a Soil Health Card.
2. **6 crops you can grow**, each checked against Tamil Nadu suitability and your soil type. On the test set, the right crop is in the 6 shown 82% of the time (top-1 accuracy is only 20%, because many crops grow in the same conditions; that is why the app shows 6 options).
3. For **each crop**:
   - **Budget needed** for your land (budget Random Forest): total, likely range, and where the money goes (seed, fertilizer, labour, irrigation, plant protection, machinery). The farmer never types a budget.
   - **Steps to grow**: land preparation to harvest, with the day of each step for that crop's duration.
   - **Schemes for this crop** that fit your profile (crop insurance, Soil Health Card, drip subsidy, machinery subsidy, solar pump, where to sell, PM-KISAN), each with why it helps, the benefit, how to apply and the official link.
   - **Loan plan** sized to the budget: Kisan Credit Card (bank) and Tamil Nadu cooperative (PACS) crop loans, the repayment period and the interest if repaid on time or late.
   - **Today's mandi prices** (Home > Today's mandi prices): every crop that markets reported today, with the price near you (₹/quintal and ₹/kg, lowest and highest), the expected yield, income, budget and profit on your own land, best profit first. Tree and plantation crops (mango, coconut, pomegranate...) are listed separately, because they bear only years after planting. Profit uses the price a farmer actually receives, not the market price: for fruits and vegetables the market price (mostly Uzhavar Sandhai and town markets, close to consumer prices) is multiplied by the farmer's share found by RBI studies (banana 31%, grapes 35%, mango 43%, tomato 33%; other fruits 35%), for grains, pulses, oilseeds and cotton 95% of the regulated-market price (5% for transport and fees); the usual post-harvest loss from the NABCONS 2022 study (fruits 10.5%, vegetables 8.2%, pulses 6.2%, oilseeds 5.2%, cereals 4.9%) is left out of the sold yield. The same rule is used in the Crop AI plan.
   - **Expected yield and profit at harvest**: yield for your land (kg and quintal, typical range per acre), today's mandi price for that crop (median of the markets in your district, else your state, else all India, from data.gov.in), expected income and profit = income − budget. When no market reported the crop today, only the yield is shown; a price is never guessed.

## What the livestock screen does

Say in the profile that you rear animals and tick which ones: cow, buffalo, goat, sheep, hen, duck, fish, pig, bullock or other. Each kind becomes a group under **My livestock**:

- **What it gives**: milk (litres a day), eggs (a day), meat (live kg a year) or fish (kg a year per fingerling), filled with typical values that the farmer edits together with the number of animals, the sale price and the feed + care cost. Fish uses today's mandi fish price when no price is entered.
- **Profit**: income, cost and profit a month for each group and for all animals together, and profit a year.
- **Animal waste for the soil**: fresh manure a day, compost a year, N-P-K it supplies and what that is worth in fertiliser, how many acres of the farm it can manure (5 t/acre), whether there is enough dung for a biogas plant and the LPG it saves, the usual 5-10% yield gain from composted manure, and practical steps (composting, vermicompost, penning sheep on the field, ducks in paddy, pond silt).
- **Sustainability score (0-100)**: manure coverage of the land (40), chemical nitrogen replaced (30), biogas (10), mix of animals (10), crop waste fed to animals (10).

All typical values are developer estimates labelled in `backend/app/knowledge/livestock.json`.

## Ask AgriMate (chat bot)

A chat bot for any question: crops, pests, livestock, weather, prices, loans, schemes, and everyday questions. Type or speak in Tamil or English.

- **Online** (Claude Opus 5.5 through the official Anthropic Python SDK) when the server has `ANTHROPIC_API_KEY` in `backend/.env` and internet. It uses the farm profile, the weather forecast, the verified knowledge base and the last 6 questions and answers, so follow-up questions work.
- **Your files**: attach photos (JPG, PNG, WebP, GIF, 5 MB) or documents (PDF 10 MB, TXT/CSV 1 MB): a sick leaf, a soil test report, a loan or scheme letter. Up to 5 files stay saved in the chat and are read with every question until you remove them, so you can ask many questions about the same document.
- **Free local AI** (Ollama): no API key and no internet needed; see below.
- **Offline** (no AI set up, no internet, or the AI service is down): a banner says why. Answers come from the verified knowledge base, plus the passages of your PDFs and text files that match the question. Photos and scanned pages need the online chat.

To switch the chat online, get a key at [console.anthropic.com](https://console.anthropic.com), put it in `backend/.env` as `ANTHROPIC_API_KEY=...` and restart the server. The key stays on the server; never commit `backend/.env`.

### Free local AI with Ollama (no API key, works without internet)

The chat can use a free AI model that runs on the server computer itself, through [Ollama](https://ollama.com). It answers any question and reads text files, PDFs with text, and photos (with a vision model such as the default `gemma3:4b`). It is slower and less exact than Claude, more so in Tamil, so each answer is labelled "Local AI answer".

1. Install Ollama from [ollama.com/download](https://ollama.com/download) (Windows: `winget install Ollama.Ollama`). It runs in the background.
2. Download the model once (about 3.3 GB; needs internet only for this step): `ollama pull gemma3:4b`
3. In `backend/.env` set `OLLAMA_URL=http://localhost:11434` (and `OLLAMA_MODEL=gemma3:4b`), then restart the server.

The Ask screen banner then says "Free local AI is on". Needs about 8 GB of free RAM; on a laptop without a graphics card an answer takes about a minute. A bigger model (for example `gemma3:12b`) is more exact but needs 16 GB of RAM or a graphics card. If `ANTHROPIC_API_KEY` is also set, Claude is used first and the local model only when Claude cannot be reached.

## Verified storage near you

The Storage screen lists **government-registered warehouses** near the farmer, from the official list of the Warehousing Development and Regulatory Authority (WDRA): 838 warehouses in Tamil Nadu (primary agricultural cooperative societies, regulated markets, warehousing corporations), of which only **active registrations that have not expired** are shown. Each one has the capacity in tonnes, address, registration valid-till date, a call button and a map link. Warehouses registered with WDRA can issue electronic negotiable warehouse receipts, which banks accept for loans against stored grain.

WDRA does not publish coordinates, so each warehouse is placed at its village or town from the address (Open-Meteo geocoding), or at the district headquarters when the village cannot be found (marked "district only"); distances are approximate. Of the 838, 752 could be placed (312 at village or town level, 440 at the district headquarters); the 86 whose district could not be found are left out. Refresh the list with `python scripts/fetch_wdra_warehouses.py`; the server loads `datasets/facilities/wdra_tamil_nadu.csv` at startup.

Start here: [docs/setup.md](docs/setup.md) · [docs/dataset_guide.md](docs/dataset_guide.md) · [docs/api_documentation.md](docs/api_documentation.md) · [docs/architecture.md](docs/architecture.md) · [docs/demo_guide.md](docs/demo_guide.md)

## Status (tested 2026-12-04)

| Feature | Status | How it was checked |
|---|---|---|
| PostgreSQL schema (22 tables), Alembic migration | Working | `alembic upgrade head` on PostgreSQL 17 |
| Auth (JWT), onboarding, profile save/edit, GPS / village search | Working; GPS now replaces the typed village and district with the place found at the GPS point (OpenStreetMap) | API tests + full onboarding in the browser; data verified in PostgreSQL |
| Crop recommendation (Random Forest) | Working: right crop in the 6 shown 82% of the time on held-out data (top-1 0.20, top-3 0.50) | 6 options with budget, steps, schemes and loan plan per crop. Unit tests + browser |
| Soil nutrient estimate (Random Forest, state + soil type → N, P, K, pH) | Working: CV R² N 0.88, P 0.72, K 0.81, pH 0.93 | Autofills the crop screen. Unit tests + browser |
| Loan plan (KCC, cooperative PACS) | Working; **rates not re-verified** (`backend/app/knowledge/loans.json`, `last_verified` null) | Unit tests + browser |
| Crop budget (Random Forest regressor) | Working; **trained on synthetic data** (`datasets/budget/crop_budget.csv`) | The farmer never types a budget. Each suggested crop shows the budget needed for the farmer's land: total, likely range, and a split by seed, fertilizer, labour, irrigation, plant protection and machinery. Unit tests + browser |
| Disease detection (validation, preprocessing, uncertain handling, treatment lookup) | **Code complete, model not trained** | Preprocessing and result logic tested; needs PlantVillage + `requirements-ml.txt` + `scripts/train_disease_model.py`. TensorFlow not installed in the test environment |
| Chat bot (Ask AgriMate), text and voice | Offline mode tested; online path tested with a mocked Claude client; **real Claude call not tested** (no `ANTHROPIC_API_KEY` in this environment) | API tests: request shape (documents before the question, history, model, refusal fallback), offline answers, status banner + browser |
| Chat documents (saved, used for every question) | Upload, limits, per-user isolation, offline passage search working; **Claude reading photos / PDFs not tested** (no key) | API + unit tests + browser |
| Free local AI (Ollama) for the chat bot | Request, status and fallback tested with a mocked Ollama server; **not tested with a real model** (Ollama not installed in this environment) | API + unit tests |
| Rainfall and season autofill | Working | Browser: Madurai, 132 mm (5-year range 77-242), season Navarai |
| Mandi prices (data.gov.in) and crop profit | Working with live prices: 12,998 market rows downloaded on 2026-12-04 (about 11 s); the "Today's mandi prices" screen lists 21 crops with price and profit for the farmer's district | Unit + API tests (app User-Agent, saved-file fallback, profit order) + browser |
| Livestock profit, edits, manure plan, sustainability score | Working; **typical values are estimates** (`livestock.json`) | Unit + API tests + browser (add from profile, edit count / milk / price) |
| Voice input / spoken answers | Implemented; **not tested on a phone** | Browser shows mic ready (Web Speech API); Android uses community speech plugins |
| Weather (Open-Meteo) + alerts | Working | Live forecast for Melur, Madurai shown on Home |
| Irrigation advisor (FAO-56 Kc x ET0) | Working | Unit tests with hand-checked numbers + browser |
| Grain storage risk and recommendations | Working | Unit + API tests + browser |
| Verified storage near you (WDRA registered warehouses, Tamil Nadu) | Working; **locations approximate** (geocoded from the address) | List fetched from WDRA 2026-12-04; loader + filter tests + browser |
| Nearby markets | Working, **no data bundled** | Shows empty state until you import an official list |
| Transport estimates + request text | Working (estimates only, no provider) | API test + browser with live geocoding |
| Government schemes + eligibility | Working; **entries not re-verified** (`last_verified` null) | API tests + browser |
| Daily schedule, task completion, rain flags | Working | API tests + browser |
| Sustainable farming | Working | API test + browser |
| Livestock records, reminders, milk | Working | API tests incl. cross-user isolation + browser |
| Android debug APK | See the build note in the final report | Gradle 9.8.2, SDK platform 37 |

Tests: `cd backend; python -m pytest -q` (50 tests; they run on the database in `backend/.env`, SQLite or PostgreSQL).

## What is never invented

Weather (no data → no number), godown or market locations, transport providers, scheme amounts or eligibility, pesticide names or doses, veterinary diagnoses, model accuracy. Costs are labelled estimates with their assumption files in `backend/app/knowledge/`.

## Layout

```
backend/   FastAPI app (app/), alembic/, tests/, requirements*.txt, .env.example
frontend/  www/ (the app), android/ (Capacitor project), capacitor.config.json, assets/ (icon, splash)
datasets/  you add Kaggle / PlantVillage data here; budget/crop_budget.csv is generated (see README inside)
models/    trained models are written here
scripts/   train_crop_model.py, train_soil_model.py, generate_budget_dataset.py, train_budget_model.py, train_disease_model.py, evaluate_models.py, import_facilities.py
docs/      setup, datasets, API, architecture, demo
```

The web app's screens live in `frontend/www/js/screens/` (one module per screen) rather than a `pages/` folder.
