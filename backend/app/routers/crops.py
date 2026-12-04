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
