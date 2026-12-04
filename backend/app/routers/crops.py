from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.ai.budget import pipeline as budget_pipeline
from app.ai.crop_recommendation import advisor, pipeline, plan
from app.ai.soil_nutrients import pipeline as soil_pipeline
from app.core.config import get_settings
from app.database.session import get_db
from app.models import CropRecommendation, FarmerProfile
from app.routers.deps import farmer, profile_dict
from app.schemas import CropRecommendIn
from app.services import knowledge, market, season
from app.services import weather as weather_service

router = APIRouter(prefix="/api/crops", tags=["crops"])


@router.get("")
def list_crops(lang: str = "en"):
    return [{"key": k, "name": knowledge.pick(c, "name", lang), "suitability": c["suitability"], "grain": c["grain"]}
            for k, c in knowledge.crops().items()]


def _soil_estimate(prof: dict, soil_type: str | None = None) -> dict | None:
    try:
        return soil_pipeline.estimate(get_settings().models_path / soil_pipeline.MODEL_FILENAME,
                                      prof.get("state"), soil_type or prof.get("soil_type"))
    except soil_pipeline.ModelNotAvailable:
        return None


@router.get("/conditions")
async def conditions(p: FarmerProfile = Depends(farmer)):
    """Autofill for Crop AI: current sowing season from place and date, and expected rainfall from weather history."""
    prof = profile_dict(p)
    out = {"season": season.current(prof.get("state")), "rainfall": None, "rainfall_error": None}
    if p.latitude is None or p.longitude is None:
        out["rainfall_error"] = "Set your location in Profile to fill rainfall automatically."
    else:
        try:
            out["rainfall"] = await weather_service.expected_rainfall(p.latitude, p.longitude)
        except HTTPException as e:
            out["rainfall_error"] = e.detail
    return out


@router.get("/prices")
def prices(crop: str, p: FarmerProfile = Depends(farmer)):
    """Today's mandi price for a crop near the farmer (district, else state, else all-India median)."""
    info = knowledge.crop(crop)
    if info is None:
        raise HTTPException(404, "Unknown crop")
    prof = profile_dict(p)
    if market.records(wait=8) is None:
        raise HTTPException(503, "Live market prices unavailable (DATA_GOV_IN_API_KEY not set or data.gov.in not reachable).")
    return {"crop": crop, "price": market.price(info.get("mandi_commodities") or [], prof.get("state") or "Tamil Nadu", prof.get("district"))}


@router.get("/market")
def market_today(language: str = "en", p: FarmerProfile = Depends(farmer)):
    """Today's mandi price near the farmer for every crop traded in the Agmarknet list, with the expected
    profit on the farmer's own land: yield x today's price - calculated budget. Best profit first."""
    prof = profile_dict(p)
    rows = market.records(wait=20)
    if rows is None:
        raise HTTPException(503, "Live market prices unavailable (DATA_GOV_IN_API_KEY not set or data.gov.in not reachable).")
    lang = "ta" if language == "ta" else "en"
    state, district = prof.get("state") or "Tamil Nadu", prof.get("district")
    area = prof.get("area_acres") or 1.0
    budget_model = get_settings().models_path / budget_pipeline.MODEL_FILENAME
    items, missing = [], []
    for key, info in knowledge.crops().items():
        commodities = info.get("mandi_commodities") or []
        if not commodities:
            continue
        price = market.price(commodities, state, district, rows)
        name = knowledge.pick(info, "name", lang)
        if not price:
            missing.append(name)
            continue
        try:
            budget = budget_pipeline.estimate(budget_model, key, prof)
        except budget_pipeline.ModelNotAvailable:
            budget = None
        cost = info.get("cost_per_acre_inr")
        total = budget["total_inr"] if budget else (round(cost[1] * area) if cost else None)
        # Orchard / plantation crops (a year or more per cycle) bear only years after planting:
        # their figures are for one year once the plants bear, so they are listed apart from seasonal crops.
        perennial = (info.get("duration_days") or [0])[0] >= 365
        items.append({"crop": key, "name": name, "price": price, "budget_inr": total, "perennial": perennial,
                      "budget_source": "model" if budget else "range_upper", "profit": plan.profit(info, area, total, price, key)})
    items.sort(key=lambda x: (x["perennial"], -((x["profit"] or {}).get("profit_mid_inr") or -10**12)))
    st = market.status()
    return {"items": items, "not_reported_today": missing, "area_acres": area, "district": district, "state": state,
            "from_saved_file": st["from_saved_file"], "saved_at": st["saved_at"], "live_loading": st["live_loading"],
            "source": market.SOURCE,
            "note": ("Profit = sellable yield on your land x the price a farmer gets - calculated budget. The farmer's price is "
                     "today's market price x the farmer's share (RBI studies: about one third for fruits and vegetables), and "
                     "the usual post-harvest loss (NABCONS 2022) is left out. Prices change by harvest; no profit is guaranteed.")}


@router.get("/soil-estimate")
def soil_estimate(soil_type: str | None = None, p: FarmerProfile = Depends(farmer)):
    """N, P, K and pH estimated by the soil Random Forest from the farmer's state and soil type."""
    est = _soil_estimate(profile_dict(p), soil_type)
    if est is None:
        raise HTTPException(503, "Soil nutrient model not trained yet. Run: python scripts/train_soil_model.py")
    return est


@router.post("/recommend")
def recommend(body: CropRecommendIn, p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    prof = profile_dict(p)
    if body.soil_type:
        prof["soil_type"] = body.soil_type
    feats = {
        "N": body.nitrogen if body.nitrogen is not None else prof["nitrogen"],
        "P": body.phosphorus if body.phosphorus is not None else prof["phosphorus"],
        "K": body.potassium if body.potassium is not None else prof["potassium"],
        "temperature": body.temperature, "humidity": body.humidity,
        "ph": body.ph if body.ph is not None else prof["ph"], "rainfall": body.rainfall,
    }
    # Missing soil values: use the soil Random Forest (state + soil type) before falling back to dataset medians.
    estimated = []
    if any(feats[k] is None for k in ("N", "P", "K", "ph")) and (est := _soil_estimate(prof)):
        for k, ek in (("N", "nitrogen"), ("P", "phosphorus"), ("K", "potassium"), ("ph", "ph")):
            if feats[k] is None:
                feats[k] = est[ek]
                estimated.append(k)
    imputed = [k for k, v in feats.items() if v is None]
    try:
        top, version = pipeline.predict_top(get_settings().models_path / pipeline.MODEL_FILENAME, feats, k=12)
    except pipeline.ModelNotAvailable as e:
        raise HTTPException(503, str(e))
    budget_model = get_settings().models_path / budget_pipeline.MODEL_FILENAME

    def estimate(crop: str):
        try:
            return budget_pipeline.estimate(budget_model, crop, prof)
        except budget_pipeline.ModelNotAvailable:
            return None  # advisor falls back to the knowledge-base cost range

    result = advisor.advise(top, prof, body.language, estimate)
    rows = market.records(wait=8)  # one cached download of today's mandi prices for all crops

    def price_for(commodities: list[str]):
        return market.price(commodities, prof.get("state") or "Tamil Nadu", prof.get("district"), rows)

    plan.attach(result, prof, bool(estimated) or body.soil_source == "ai", body.language, price_for)
    result.update({
        "model_version": version,
        "imputed_inputs": imputed,
        "estimated_inputs": estimated,
        "soil_used": {k: feats[k] for k in ("N", "P", "K", "ph")},
        "note": ("Some soil values were not provided; the model used typical dataset values, so confidence is lower."
                 if imputed else None),
        "market_prices": "live" if rows else "unavailable",
        "disclaimer": "Model output combined with Tamil Nadu crop knowledge. Costs and yields are estimates from documented assumptions; profit uses today's mandi price, which changes by harvest. No yield or profit is guaranteed.",
    })
    db.add(CropRecommendation(farmer_id=p.id, inputs={**feats, "season": body.season}, results=result, model_version=version))
    db.commit()
    return result
