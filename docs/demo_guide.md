# Hackathon demo guide (about 6 minutes)

## Before you present
1. Backend running with `--host 0.0.0.0`; `GET /api/health` shows `database: ok`.
2. Crop model trained (`crop_model: true`) and, if time allowed, disease model trained. If not, demo the honest `503` states and say why.
3. `ANTHROPIC_API_KEY` set in `backend/.env` for live AI answers (`llm_configured: true`). Without it, show the labelled offline answer.
4. Phone on the same Wi-Fi, app installed, server address entered. Tamil TTS voice installed on the phone.
5. Demo account used during development (local test data only): phone `9000000101`, password `demo-farm-2026`. It is labelled "Demo Farmer" (Melur, Madurai, 2.5 acres, clay loam, canal water). Create a fresh one on stage if you prefer.

## Story
| Step | Screen | What to show | What to say |
|---|---|---|---|
| 1 | First run | Language choice in Tamil, phone sign-up, five short steps, Skip on unknown soil values | "Built for farmers who don't know their NPK; nothing is mandatory except what we truly need." |
| 2 | Home | Live Open-Meteo weather with the source line, rain alert, today's tasks | "This is a forecast for the area, not a sensor, and we say so on screen." |
| 3 | Crop AI | Fill from weather, rainfall, recommend; open a card's reasons | "Random Forest gives probabilities; our Tamil Nadu knowledge base adjusts for suitability, soil and water, shows why, and a second Random Forest calculates the budget each crop needs on this farmer's land." |
| 4 | Plan this crop | Day-by-day plan, tick a task, rain warning badge | Tasks are stored in PostgreSQL. |
| 5 | Disease check | Photo of a tomato leaf | Confidence; uncertain photos are not forced into a disease; no pesticide doses, ever. |
| 6 | Ask (voice) | Tamil: "என் நெல் பயிருக்கு எப்போ தண்ணி விடணும்?" | Speech to text on device, grounded answer, spoken back in Tamil, sources listed. |
| 7 | Water planner | Dry soil, flood irrigation | Litres per acre with the FAO-56 calculation shown; AWD and drip tips. |
| 8 | Storage | 1,800 kg paddy at 16% moisture, open yard | High risk with the reasons, cheapest protection first, checklist. |
| 9 | Transport | 1,800 kg to Madurai | Estimated costs per vehicle, shared transport cheapest, shareable request text. |
| 10 | Schemes | "May apply to you", read aloud | Official links; "not re-checked in this version" is shown rather than hidden. |

## Be upfront about
- Cost, transport and storage figures are estimates from documented assumptions.
- No godown, market or transport provider data is bundled; the import script takes official lists.
- Scheme entries have `last_verified = null` until someone checks them against the official portals.
