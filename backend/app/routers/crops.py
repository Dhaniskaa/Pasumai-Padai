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
from app.services import knowledge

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
    plan.attach(result, prof, bool(estimated) or body.soil_source == "ai", body.language)
    result.update({
        "model_version": version,
        "imputed_inputs": imputed,
        "estimated_inputs": estimated,
        "soil_used": {k: feats[k] for k in ("N", "P", "K", "ph")},
        "note": ("Some soil values were not provided; the model used typical dataset values, so confidence is lower."
                 if imputed else None),
        "disclaimer": "Model output combined with Tamil Nadu crop knowledge. Costs are estimates from documented assumptions. No yield or profit is guaranteed.",
    })
    db.add(CropRecommendation(farmer_id=p.id, inputs={**feats, "season": body.season}, results=result, model_version=version))
    db.commit()
    return result
