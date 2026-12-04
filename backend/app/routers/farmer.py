from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models import CattleInformation, FarmerProfile, LandDetail, SoilInformation
from app.routers.deps import LAND_FIELDS, PROFILE_FIELDS, SOIL_FIELDS, farmer, profile_dict
from app.schemas import ProfileIn
from app.services import weather as weather_service
from app.utils.geo import is_in_tamil_nadu

router = APIRouter(prefix="/api/farmer", tags=["farmer"])


def _kinds(db: Session, p: FarmerProfile) -> list[str]:
    return sorted(set(db.scalars(select(CattleInformation.cattle_type).where(CattleInformation.farmer_id == p.id))))


def _view(db: Session, p: FarmerProfile) -> dict:
    return {**profile_dict(p), "livestock_kinds": _kinds(db, p)}


@router.get("/profile")
def get_profile(p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    return _view(db, p)


@router.put("/profile")
def update_profile(body: ProfileIn, p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    data = body.model_dump(exclude_unset=True)
    kinds = data.pop("livestock_kinds", None)
    p.land = p.land or LandDetail()
    p.soil = p.soil or SoilInformation()
    for k, v in data.items():
        target = p.land if k in LAND_FIELDS else p.soil if k in SOIL_FIELDS else p if k in PROFILE_FIELDS else None
        if target is not None:
            setattr(target, k, v)
    if kinds and p.has_cattle is not False:
        have = set(_kinds(db, p))
        db.add_all(CattleInformation(farmer_id=p.id, cattle_type=k, count=1) for k in dict.fromkeys(kinds) if k not in have)
        p.has_cattle = True
    db.commit()
    db.refresh(p)
    return _view(db, p)


@router.get("/places")
async def search_places(q: str = Query(min_length=2, max_length=100)):
    """Village/town search (Open-Meteo geocoding) for farmers who do not share GPS."""
    return await weather_service.geocode(q)


@router.get("/where")
async def where_am_i(lat: float = Query(ge=-90, le=90), lon: float = Query(ge=-180, le=180)):
    """Village and district of a GPS point, to fill the address when the farmer uses GPS."""
    return await weather_service.reverse_geocode(lat, lon)


@router.get("/verify-location")
def verify_location(
    lat: float | None = Query(None, ge=-90, le=90),
    lon: float | None = Query(None, ge=-180, le=180),
    state: str | None = Query(None, max_length=60),
    district: str | None = Query(None, max_length=120),
):
    """Verify whether a coordinate or place is within Tamil Nadu."""
    in_tn = is_in_tamil_nadu(lat, lon, state, district)
    return {"in_tamil_nadu": in_tn, "state": state, "district": district, "latitude": lat, "longitude": lon}
