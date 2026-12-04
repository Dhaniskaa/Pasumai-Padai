from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.ai.disease_detection import predictor
from app.core.config import get_settings
from app.database.session import get_db
from app.models import DiseaseDetectionRecord, FarmerProfile
from app.routers.deps import farmer

router = APIRouter(prefix="/api/disease", tags=["disease"])
ALLOWED = {"image/jpeg", "image/png", "image/webp"}


@router.post("/detect")
async def detect(image: UploadFile = File(...), language: str = Form("en"),
                 p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    if image.content_type not in ALLOWED:
        raise HTTPException(415, "Upload a JPG, PNG or WEBP photo of a leaf.")
    data = await image.read(predictor.MAX_BYTES + 1)
    lang = "ta" if language == "ta" else "en"
    try:
        raw = predictor.classify(get_settings().models_path, data)
    except predictor.InvalidImage as e:
        raise HTTPException(422, str(e))
    except predictor.ModelNotAvailable as e:
        raise HTTPException(503, str(e))
    out = predictor.explain(raw, lang)
    db.add(DiseaseDetectionRecord(farmer_id=p.id, predicted_label=raw["top"][0]["label"],
                                  confidence=raw["top"][0]["probability"], status=raw["status"], top_k=raw["top"]))
    db.commit()
    return out
