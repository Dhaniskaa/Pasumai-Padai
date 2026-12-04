# Architecture

```
Android phone (Capacitor WebView)            Laptop / server
┌──────────────────────────────┐   HTTPS/HTTP  ┌───────────────────────────────────────────┐
│ www/  HTML + CSS + vanilla JS │ ───────────▶ │ FastAPI (uvicorn)                          │
│  js/app.js     hash router    │   JSON + JWT  │  routers/  auth farmer crops disease       │
│  js/screens/*  one per screen │              │            assistant advisory farmlife       │
│  js/voice.js   speech layer   │              │  ai/       crop_recommendation (RF)         │
│  js/device.js  GPS            │              │            disease_detection (MobileNetV2)  │
│ Native plugins: Geolocation,  │              │            irrigation  grain_storage         │
│  SpeechRecognition, TTS,      │              │            transport   assistant (RAG+LLM)   │
│  SplashScreen                 │              │  services/ weather (Open-Meteo) knowledge    │
└──────────────────────────────┘              │  knowledge/*.json  verified facts + sources  │
                                              └──────────────┬───────────────┬────────────┘
                                                             │ SQLAlchemy     │ httpx
                                                       PostgreSQL 17    Open-Meteo, Anthropic API
```

## Principles

- **Model output is never shown alone.** Crop predictions pass through `ai/crop_recommendation/advisor.py`, which applies Tamil Nadu suitability, soil and groundwater factors and returns every factor as a reason. The budget for each crop is calculated, not asked: `ai/budget/pipeline.py` (multi-output Random Forest regressor) predicts the cost per acre by head from crop, area, soil, water source, irrigation method and tractor. Disease labels are mapped to `knowledge/diseases.json`; low confidence returns `uncertain`.
- **Every number says where it came from.** Weather carries the Open-Meteo source label ("forecast, not a sensor"); irrigation returns its calculation steps; costs are labelled as estimates with the assumption file named; schemes carry `official_source` and `last_verified`.
- **Nothing invented.** Storage facilities and markets come only from imported official lists (empty state otherwise). No transport provider is connected; the request flow produces shareable text.
- **The LLM is grounded.** `ai/assistant/service.py` retrieves the top knowledge passages (TF-IDF with a Tamil/Tanglish synonym map), adds the farmer profile and forecast, and a system prompt forbids invented schemes, amounts, eligibility and pesticide doses. Without an API key or on any API error it returns a labelled offline answer built from the same passages.

## Modules and tables

| Module | Router | Tables |
|---|---|---|
| Authentication | `routers/auth.py` | users |
| Farmer profile | `routers/farmer.py` | farmer_profiles, land_details, soil_information |
| Crop recommendation | `routers/crops.py` | crop_information, crop_recommendations |
| Disease detection | `routers/disease.py` | disease_detection_records |
| Assistant (text + voice) | `routers/assistant.py` | advisory_history |
| Weather | `routers/advisory.py` | weather_records (30-minute cache) |
| Irrigation | `routers/advisory.py` | irrigation_advisories |
| Grain storage | `routers/advisory.py` | harvest_records, storage_recommendations, storage_facilities |
| Transport and markets | `routers/advisory.py` | transport_requests, market_information |
| Schemes | `routers/farmlife.py` | government_schemes |
| Daily schedule | `routers/farmlife.py` | farming_schedules, daily_tasks |
| Cattle | `routers/farmlife.py` | cattle_information, cattle_reminders, cattle_milk_records |

Migrations: `backend/alembic/`. Knowledge rows (crops, schemes) are upserted from JSON at startup by `services/seed.py`.

## Voice

`www/js/voice.js` picks a provider at runtime: Capacitor community plugins on Android (`@capacitor-community/speech-recognition`, `@capacitor-community/text-to-speech`), the Web Speech API in a browser, or text only. Speech-to-text runs on the device; `POST /api/assistant/voice` receives the transcript. To add a cloud speech API (for phones without a Tamil recognizer), add a provider in `voice.js` that records audio and posts it to a new backend endpoint; the screens do not change.

## Security

- Passwords: PBKDF2-SHA256, 600,000 iterations, per-user salt (stdlib).
- JWT (HS256) signed with `JWT_SECRET` from `.env`; the app refuses to start with a secret under 32 characters.
- `ANTHROPIC_API_KEY` lives only in `backend/.env`; the app never sees it.
- Every farmer-owned record is checked against the signed-in farmer before read/update/delete.
- Uploads: content type allow-list, 8 MB cap, Pillow `verify()` before decoding.
- Known shortcut: the app keeps the JWT in `localStorage`; use secure storage for production.
