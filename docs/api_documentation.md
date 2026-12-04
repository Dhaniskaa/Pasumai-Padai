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
| GET | `/api/farmer/profile` | Flat profile: personal, location, land, soil, resources, `onboarded`, `livestock_kinds` |
| PUT | `/api/farmer/profile` | Partial update; any subset of fields. Validated ranges (pH 0–14, NPK 0–500, enums for soil, groundwater, irrigation method). `livestock_kinds: ["cow", "hen", ...]` adds a livestock group (count 1, editable) for each kind not yet listed |
| GET | `/api/farmer/places?q=Melur` | Village/town search via Open-Meteo geocoding |
| GET | `/api/farmer/where?lat=&lon=` | Village / town and district at a GPS point (OpenStreetMap Nominatim, cached per ~100 m): `{village, district, state, latitude, longitude, source}`. `503` when the lookup service cannot be reached |

## Crops and disease
| Method | Path | Notes |
|---|---|---|
| GET | `/api/crops?lang=ta` | Crops in the knowledge base with suitability |
| POST | `/api/crops/recommend` | `{nitrogen?, phosphorus?, potassium?, temperature?, humidity?, ph?, rainfall, season?, soil_type?, soil_source?: "test"|"ai", language}`. Missing soil values come from the soil Random Forest (listed in `estimated_inputs`), then dataset medians (`imputed_inputs`). Returns `recommended` (up to 6 crops that suit the soil and climate) and `alternatives`; each crop has `model_confidence`, `adjusted_score`, `reasons`, suitability, duration, water need, `budget` (`total_inr`, `per_acre_inr`, `range_inr`, `breakdown_inr`), `estimated_cost_inr`, risks and `plan` (`steps[]` with day offsets, `schemes[]` with why/benefits/apply/official_source, `loan` with amount, months and KCC / PACS options with interest if repaid on time or late) and `profit` (`yield_kg`, `yield_quintal`, `price` or null, `income_inr`, `profit_inr` = income − budget, `profit_mid_inr`). `market_prices` is `live` or `unavailable`. `503` until the crop model is trained |
| GET | `/api/crops/conditions` | Autofill for Crop AI: `season` (`{season, system, month, state}` from today's date and the profile state) and `rainfall` (`{rainfall_mm, min_mm, max_mm, years, window_days, source}`: next-90-day rain averaged over the last 5 years at the profile location, Open-Meteo archive) or `rainfall_error` |
| GET | `/api/crops/prices?crop=` | Today's mandi price for a crop near the farmer: `{modal_inr_per_quintal, per_kg_inr, min/max, level: district\|state\|india, markets, example_market, date, source}`. `503` without `DATA_GOV_IN_API_KEY` or when data.gov.in is unreachable |
| GET | `/api/crops/market?language=en` | Today's mandi price near the farmer for every crop markets reported, with expected profit on the farmer's land: `{items: [{crop, name, price, budget_inr, perennial, profit}], not_reported_today, area_acres, district, state, from_saved_file, saved_at, live_loading, source, note}`. Seasonal crops first, then tree crops, each by profit. `503` when no prices at all |
| GET | `/api/crops/soil-estimate?soil_type=` | N, P, K (kg/ha, dataset scale) and pH for the profile's state and the given (or profile) soil type, with `typical_error` and `model_version`. `503` until `scripts/train_soil_model.py` has run |
| POST | `/api/disease/detect` | multipart `image` (JPG/PNG/WEBP, max 8 MB) + `language`. Returns `status` `confident` or `uncertain`, `top[3]`, and for confident results `result` (crop, disease, symptoms, prevention, treatment policy). `415` wrong type, `422` unreadable image, `503` until the model is trained |

## Assistant
| Method | Path | Notes |
|---|---|---|
| GET | `/api/assistant/status` | `{online, provider: "claude"\|"ollama"\|null, model, reason}`: Claude when the server has `ANTHROPIC_API_KEY`, else the local Ollama model when `OLLAMA_URL` is set and the model is downloaded; otherwise the reason answers are offline |
| POST | `/api/assistant/chat` | `{question, language, crop?, growth_stage?}` → `{answer, mode: "llm"\|"offline", provider?: "claude"\|"ollama", reason?, sources[], document_passages[]?, documents_used[], weather_used, model?}`. Uses the farmer's saved documents and the last 6 questions and answers |
| GET / POST | `/api/assistant/documents` | List / save photos and documents for the chat (`multipart/form-data`, `files`: up to 4 at a time, 5 kept; JPEG/PNG/WebP/GIF ≤ 5 MB, PDF ≤ 10 MB, TXT/CSV/MD ≤ 1 MB). Images and PDFs go to Claude as image / document blocks with every question. `415` wrong type, `413` too large, `422` too many |
| DELETE | `/api/assistant/documents/{id}` | Remove a saved file |
| POST | `/api/assistant/ask` | One step: `multipart/form-data` `question`, `language`, `files` → saves the files, then answers like `/chat` plus `attachments[]` |
| POST | `/api/assistant/voice` | Same body; the transcript comes from on-device speech recognition. Logged with channel `voice` |
| GET | `/api/assistant/history` | Last 30 questions and answers |

## Weather, irrigation, storage, transport
| Method | Path | Notes |
|---|---|---|
| GET | `/api/weather/current?lat=&lon=` | Defaults to profile location. Current conditions, today, alerts, source label. `503` if Open-Meteo is down (no guessed values) |
| GET | `/api/weather/forecast` | 7-day daily forecast incl. FAO ET0 |
| POST | `/api/irrigation/advice` | `{crop, stage? \| days_after_sowing?, soil_moisture?: dry\|moist\|wet, irrigation_method?, ...}` → decision, 3-day water need (mm, L/acre, L total), next assessment date, calculation steps, tips |
| POST | `/api/storage/analyze` | `{grain, quantity_kg, harvest_date?, storage_space, budget_inr?, existing_facilities[], moisture_pct?}` → risk level, scored factors, warnings, options with cost estimates, checklist, reminders |
| GET | `/api/storage/nearby?radius_km=50` | Verified facilities only (WDRA registered warehouses, loaded from `datasets/facilities/wdra_*.csv`): active and unexpired, nearest first, up to 25 within the radius, else the nearest 5 with `beyond_radius: true`. Each has `capacity_tonnes`, `address`, `contact`, `registration_id`, `valid_until`, `location_precision` (town / district), `distance_km` (approximate) |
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
| GET | `/api/livestock/types?lang=` | Kinds (cow, buffalo, goat, sheep, hen, duck, fish, pig, bullock, other) with typical products, output, price, cost and manure (estimates) |
| GET / POST | `/api/cattle` | List / add groups (`cattle_type`, `count`, `breed`, vet contact, optional `product`, `output_qty` per animal, `output_period` day\|month\|year, `sale_price_inr`, `cost_month_inr` per animal). List items carry `economics` (output, income, cost, profit a month); the list has `summary` (totals and `manure`: compost, N-P-K, fertiliser value, acres covered, biogas, `sustainability {score, level, parts}`, advice) |
| PATCH | `/api/cattle/{id}` | Edit any of the fields above; `null` for output / price / cost goes back to the typical value |
| DELETE | `/api/cattle/{id}` | Remove |
| POST | `/api/cattle/{id}/reminders` | `{kind: feeding\|vaccination\|other, title, due_date}` |
| POST | `/api/cattle/{id}/reminders/{rid}/done` | Toggle done |
| POST | `/api/cattle/{id}/milk` | `{day, litres}` |
| GET | `/api/sustainable?lang=` | Practices with cautions and source |

## Meta
`GET /api/health` → `{database, crop_model, disease_model, llm_configured}`.
