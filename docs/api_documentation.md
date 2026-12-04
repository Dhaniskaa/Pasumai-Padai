# API documentation

Interactive docs with request/response schemas: `http://<server>:8000/docs` (Swagger) and `/redoc`.

All endpoints except auth, `/api/health`, `/api/crops`, `/api/schemes` and `/api/sustainable` need `Authorization: Bearer <token>`. Errors return `{"detail": "..."}` with a plain-language message. `lang` / `language` is `en` or `ta`.

## Auth
| Method | Path | Body | Returns |
|---|---|---|---|
| POST | `/api/auth/register` | `{phone, password}` | `201 {token, onboarded:false}`; `409` if registered |
| POST | `/api/auth/login` | `{phone, password}` | `{token, onboarded}`; `401` on wrong password |

## Farmer profile
| Method | Path | Notes |
|---|---|---|
| GET | `/api/farmer/profile` | Flat profile: personal, location, land, soil, resources, `onboarded` |
| PUT | `/api/farmer/profile` | Partial update; any subset of fields. Validated ranges (pH 0–14, NPK 0–500, enums for soil, groundwater, irrigation method) |
| GET | `/api/farmer/places?q=Melur` | Village/town search via Open-Meteo geocoding |

## Crops and disease
| Method | Path | Notes |
|---|---|---|
| GET | `/api/crops?lang=ta` | Crops in the knowledge base with suitability |
| POST | `/api/crops/recommend` | `{nitrogen?, phosphorus?, potassium?, temperature?, humidity?, ph?, rainfall, season?, language}`. Missing soil values fall back to the profile, then to imputation (listed in `imputed_inputs`). Returns `recommended[3]`, `alternatives`, each with `model_confidence`, `adjusted_score`, `reasons`, suitability, duration, water need, `estimated_cost_inr` (low–high), `budget` (calculated by the budget Random Forest from the crop and the farmer's land: `total_inr`, `per_acre_inr`, `range_inr`, `breakdown_inr` by cost head; `null` until `scripts/train_budget_model.py` has run, then `estimated_cost_inr` falls back to the knowledge-base range), risks. The farmer never enters a budget. `503` until the model is trained |
| POST | `/api/disease/detect` | multipart `image` (JPG/PNG/WEBP, max 8 MB) + `language`. Returns `status` `confident` or `uncertain`, `top[3]`, and for confident results `result` (crop, disease, symptoms, prevention, treatment policy). `415` wrong type, `422` unreadable image, `503` until the model is trained |

## Assistant
| Method | Path | Notes |
|---|---|---|
| POST | `/api/assistant/chat` | `{question, language, crop?, growth_stage?}` → `{answer, mode: "llm"\|"offline", sources[], weather_used}` |
| POST | `/api/assistant/voice` | Same body; the transcript comes from on-device speech recognition. Logged with channel `voice` |
| GET | `/api/assistant/history` | Last 30 questions and answers |

## Weather, irrigation, storage, transport
| Method | Path | Notes |
|---|---|---|
| GET | `/api/weather/current?lat=&lon=` | Defaults to profile location. Current conditions, today, alerts, source label. `503` if Open-Meteo is down (no guessed values) |
| GET | `/api/weather/forecast` | 7-day daily forecast incl. FAO ET0 |
| POST | `/api/irrigation/advice` | `{crop, stage? \| days_after_sowing?, soil_moisture?: dry\|moist\|wet, irrigation_method?, ...}` → decision, 3-day water need (mm, L/acre, L total), next assessment date, calculation steps, tips |
| POST | `/api/storage/analyze` | `{grain, quantity_kg, harvest_date?, storage_space, budget_inr?, existing_facilities[], moisture_pct?}` → risk level, scored factors, warnings, options with cost estimates, checklist, reminders |
| GET | `/api/storage/nearby?radius_km=50` | Imported verified facilities only; empty with a note otherwise |
| POST | `/api/transport/estimate` | `{produce, quantity_kg, destination, dest_lat?, dest_lon?, delivery_date?, budget_inr?}` → distance, per-vehicle cost ranges (one way and with empty return), cheapest fit, handling tips, `request_id` |
| POST | `/api/transport/requests/{id}/submit` | Marks the request ready and returns shareable text (no provider is contacted) |
| GET | `/api/markets/nearby?radius_km=80` | Imported verified markets only |

## Schemes, schedule, cattle, sustainable farming
| Method | Path | Notes |
|---|---|---|
| GET | `/api/schemes?lang=&category=` | All schemes/rights with official source and `last_verified` |
| GET | `/api/schemes/eligible?lang=` | Schemes whose basic conditions match the profile (farmer, land, water source) |
| POST | `/api/schedule` | `{crop, sowing_date}` creates the active plan (previous plans deactivated) |
| GET | `/api/schedule?lang=` | Progress, today, overdue, upcoming, all tasks, with rain warnings for weather-sensitive tasks |
| POST | `/api/schedule/tasks/complete` | `{task_id, completed}` |
| GET / POST | `/api/cattle` | List / add animals (`cattle_type`, `breed`, `count`, vet contact) |
| DELETE | `/api/cattle/{id}` | Remove |
| POST | `/api/cattle/{id}/reminders` | `{kind: feeding\|vaccination\|other, title, due_date}` |
| POST | `/api/cattle/{id}/reminders/{rid}/done` | Toggle done |
| POST | `/api/cattle/{id}/milk` | `{day, litres}` |
| GET | `/api/sustainable?lang=` | Practices with cautions and source |

## Meta
`GET /api/health` → `{database, crop_model, disease_model, llm_configured}`.
