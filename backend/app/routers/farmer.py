from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models import FarmerProfile, LandDetail, SoilInformation
from app.routers.deps import LAND_FIELDS, PROFILE_FIELDS, SOIL_FIELDS, farmer, profile_dict
from app.schemas import ProfileIn
from app.services import weather as weather_service

router = APIRouter(prefix="/api/farmer", tags=["farmer"])


@router.get("/profile")
def get_profile(p: FarmerProfile = Depends(farmer)):
    return profile_dict(p)


@router.put("/profile")
def update_profile(body: ProfileIn, p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    data = body.model_dump(exclude_unset=True)
    p.land = p.land or LandDetail()
    p.soil = p.soil or SoilInformation()
    for k, v in data.items():
        target = p.land if k in LAND_FIELDS else p.soil if k in SOIL_FIELDS else p if k in PROFILE_FIELDS else None
        if target is not None:
            setattr(target, k, v)
    db.commit()
    db.refresh(p)
    return profile_dict(p)


@router.get("/places")
async def search_places(q: str = Query(min_length=2, max_length=100)):
    """Village/town search (Open-Meteo geocoding) for farmers who do not share GPS."""
    return await weather_service.geocode(q)
