from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.ai.budget import pipeline as budget_pipeline
from app.ai.crop_recommendation import advisor, pipeline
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


@router.post("/recommend")
def recommend(body: CropRecommendIn, p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    prof = profile_dict(p)
    feats = {
        "N": body.nitrogen if body.nitrogen is not None else prof["nitrogen"],
        "P": body.phosphorus if body.phosphorus is not None else prof["phosphorus"],
        "K": body.potassium if body.potassium is not None else prof["potassium"],
        "temperature": body.temperature, "humidity": body.humidity,
        "ph": body.ph if body.ph is not None else prof["ph"], "rainfall": body.rainfall,
    }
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
    result.update({
        "model_version": version,
        "imputed_inputs": imputed,
        "note": ("Some soil values were not provided; the model used typical dataset values, so confidence is lower."
                 if imputed else None),
        "disclaimer": "Model output combined with Tamil Nadu crop knowledge. Costs are estimates from documented assumptions. No yield or profit is guaranteed.",
    })
    db.add(CropRecommendation(farmer_id=p.id, inputs={**feats, "season": body.season}, results=result, model_version=version))
    db.commit()
    return result
