"""Combines Random Forest probabilities with the Tamil Nadu regional knowledge base.

The adjustment is transparent: every factor applied is returned in `reasons`.
"""
from app.services import knowledge

SHOW = 6  # crop options shown with budget, steps, schemes and loan
SUIT_FACTOR = {"suited": 1.0, "limited": 0.6, "not_suited": 0.15}
GROUNDWATER_LIMIT_MM = {"poor": 600, "none": 500}  # above this seasonal need, flag water risk


def advise(model_top: list[dict], farmer: dict, lang: str = "en", estimate=None) -> dict:
    """`estimate(crop) -> dict | None` is the budget Random Forest; without it the knowledge-base range is used."""
    area = farmer.get("area_acres") or 1.0
    soil = farmer.get("soil_type")
    gw = farmer.get("groundwater")
    ranked = []
    for item in model_top:
        info = knowledge.crop(item["crop"])
        if info is None:
            continue
        score, reasons = item["probability"], []
        suit = info["suitability"]
        score *= SUIT_FACTOR[suit]
        if suit != "suited":
            reasons.append(knowledge.pick(info, "note", lang))

        soil_fit = None
        if soil:
            soil_fit = soil in info["soils"]
            if not soil_fit:
                score *= 0.8
                reasons.append({"en": "Your soil type is not among the usual soils for this crop.",
                                "ta": "உங்கள் மண் வகை இந்தப் பயிருக்கு வழக்கமானதல்ல."}[lang])

        water = info.get("water_mm")
        water_risk = bool(gw in GROUNDWATER_LIMIT_MM and water and water[0] > GROUNDWATER_LIMIT_MM[gw])
        if water_risk:
            score *= 0.7
            reasons.append({"en": "High water need for your groundwater level.",
                            "ta": "உங்கள் நிலத்தடி நீர் அளவுக்கு நீர் தேவை அதிகம்."}[lang])

        # Budget is calculated, never asked: RF estimate for this crop on this land, else the KB range x area.
        budget = estimate(item["crop"]) if estimate else None
        cost = info.get("cost_per_acre_inr")
        est_cost = budget["range_inr"] if budget else [round(cost[0] * area), round(cost[1] * area)] if cost else None

        ranked.append({
            "crop": item["crop"],
            "name": knowledge.pick(info, "name", lang),
            "model_confidence": item["probability"],
            "adjusted_score": round(score, 4),
            "suitability": suit,
            "soil_fit": soil_fit,
            "duration_days": info["duration_days"],
            "water_mm": water,
            "water_risk": water_risk,
            "seasons": knowledge.pick(info, "seasons", lang),
            "estimated_cost_inr": est_cost,
            "budget": budget,
            "risks": info[f"risks_{lang}"] if f"risks_{lang}" in info else info["risks_en"],
            "reasons": reasons,
        })
    ranked.sort(key=lambda r: r["adjusted_score"], reverse=True)
    # Show up to SHOW crops that suit this soil and climate (not unsuited, soil not a mismatch, model >= 1 %),
    # so the farmer sees the variety they can grow; the rest stay as alternatives.
    fits = [r for r in ranked if r["suitability"] != "not_suited" and r["soil_fit"] is not False and r["model_confidence"] >= 0.01]
    shown = (fits + [r for r in ranked if r not in fits])[:SHOW]
    return {"recommended": shown, "alternatives": [r for r in fits if r not in shown]}
