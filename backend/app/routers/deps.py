from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.security import current_user
from app.database.session import get_db
from app.models import FarmerProfile, LandDetail, SoilInformation, User
from app.services import weather as weather_service
from app.utils.geo import is_in_tamil_nadu

LAND_FIELDS = ("area_acres", "groundwater", "water_source", "irrigation_method")
SOIL_FIELDS = ("soil_type", "soil_quality", "ph", "nitrogen", "phosphorus", "potassium")
PROFILE_FIELDS = ("is_farmer", "name", "language", "village", "district", "state", "latitude", "longitude",
                  "budget_inr", "has_tractor", "machinery", "has_cattle", "experience_years", "current_crop")


def farmer(user: User = Depends(current_user), db: Session = Depends(get_db)) -> FarmerProfile:
    p = user.profile
    if p is None:
        p = FarmerProfile(user_id=user.id, land=LandDetail(), soil=SoilInformation())
        db.add(p)
        db.commit()
    return p


def profile_dict(p: FarmerProfile) -> dict:
    d = {f: getattr(p, f) for f in PROFILE_FIELDS}
    d.update({f: getattr(p.land, f) if p.land else None for f in LAND_FIELDS})
    d.update({f: getattr(p.soil, f) if p.soil else None for f in SOIL_FIELDS})
    d["onboarded"] = p.name is not None
    has_loc = (p.latitude is not None and p.longitude is not None) or bool(p.district)
    d["in_tamil_nadu"] = (
        is_in_tamil_nadu(p.latitude, p.longitude, p.state, p.district) if has_loc else None
    )
    return d


async def optional_weather(db: Session, p: FarmerProfile) -> dict | None:
    """Weather for the farmer's saved location, or None if no location / service down (never a guess)."""
    if p.latitude is None or p.longitude is None:
        return None
    try:
        return await weather_service.get_forecast(db, p.latitude, p.longitude)
    except HTTPException:
        return None
