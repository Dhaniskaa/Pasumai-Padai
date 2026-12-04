"""Weather, irrigation, grain storage, transport and market endpoints."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.grain_storage import analyzer
from app.ai.irrigation import advisor as irrigation
from app.ai.transport import estimator
from app.database.session import get_db
from app.models import (FarmerProfile, HarvestRecord, IrrigationAdvisory, MarketInformation, StorageFacility,
                        StorageRecommendation, TransportRequest)
from app.routers.deps import farmer, optional_weather, profile_dict
from app.schemas import IrrigationIn, StorageIn, TransportIn
from app.services import weather as weather_service
from app.utils.geo import haversine_km

router = APIRouter(prefix="/api", tags=["advisory"])


def _coords(p: FarmerProfile, lat: float | None, lon: float | None) -> tuple[float, float]:
    lat, lon = (lat, lon) if lat is not None and lon is not None else (p.latitude, p.longitude)
    if lat is None or lon is None:
        raise HTTPException(400, "Location not set. Share GPS or choose your village in Profile.")
    return lat, lon


@router.get("/weather/current")
async def weather_current(lat: float | None = Query(None, ge=-90, le=90), lon: float | None = Query(None, ge=-180, le=180),
                          p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    w = await weather_service.get_forecast(db, *_coords(p, lat, lon))
    return {"source": w["source"], "fetched_at": w["fetched_at"], "current": w["current"],
            "today": w["daily"][0] if w["daily"] else None, "alerts": w["alerts"]}


@router.get("/weather/forecast")
async def weather_forecast(lat: float | None = Query(None, ge=-90, le=90), lon: float | None = Query(None, ge=-180, le=180),
                           p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    return await weather_service.get_forecast(db, *_coords(p, lat, lon))


@router.post("/irrigation/advice")
async def irrigation_advice(body: IrrigationIn, p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    prof = profile_dict(p)
    weather = await weather_service.get_forecast(db, *_coords(p, None, None))
    inp = body.model_dump()
    for k in ("soil_type", "irrigation_method", "groundwater", "area_acres"):
        inp[k] = inp[k] or prof.get(k)
    try:
        advice = irrigation.advise(inp, weather, body.language)
    except ValueError as e:
        raise HTTPException(422, str(e))
    db.add(IrrigationAdvisory(farmer_id=p.id, inputs=inp, advice=advice))
    db.commit()
    return advice


@router.post("/storage/analyze")
async def storage_analyze(body: StorageIn, p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    weather = await optional_weather(db, p)
    inp = body.model_dump(mode="json")
    try:
        result = analyzer.analyze(inp, weather, body.language)
    except ValueError as e:
        raise HTTPException(422, str(e))
    harvest = HarvestRecord(farmer_id=p.id, grain=body.grain, quantity_kg=body.quantity_kg,
                            harvest_date=body.harvest_date, moisture_pct=body.moisture_pct)
    db.add(harvest)
    db.flush()
    db.add(StorageRecommendation(farmer_id=p.id, harvest_id=harvest.id, risk_level=result["risk_level"], result=result))
    db.commit()
    return result


def _nearby(db: Session, model, p: FarmerProfile, radius_km: float) -> dict:
    lat, lon = _coords(p, None, None)
    rows = db.scalars(select(model)).all()
    items = sorted(
        ({"id": r.id, "name": r.name, "district": r.district, "distance_km": round(haversine_km(lat, lon, r.latitude, r.longitude), 1),
          "latitude": r.latitude, "longitude": r.longitude, "source": r.source,
          "verified_on": r.verified_on.isoformat() if r.verified_on else None,
          **({"capacity_tonnes": r.capacity_tonnes, "operator": r.operator, "contact": r.contact} if model is StorageFacility else
             {"market_type": r.market_type})}
         for r in rows),
        key=lambda x: x["distance_km"])
    items = [i for i in items if i["distance_km"] <= radius_km]
    return {"items": items, "verified_records_loaded": len(rows),
            "note": None if rows else "No verified records imported yet. Load an official list with scripts/import_facilities.py; nothing is invented."}


@router.get("/storage/nearby")
def storage_nearby(radius_km: float = Query(50, gt=0, le=300), p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    return _nearby(db, StorageFacility, p, radius_km)


@router.get("/markets/nearby")
def markets_nearby(radius_km: float = Query(80, gt=0, le=300), p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    return _nearby(db, MarketInformation, p, radius_km)


@router.post("/transport/estimate")
async def transport_estimate(body: TransportIn, p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    olat, olon = _coords(p, None, None)
    dlat, dlon, dest_name = body.dest_lat, body.dest_lon, body.destination
    if dlat is None or dlon is None:
        found = await weather_service.geocode(body.destination)
        if not found:
            raise HTTPException(404, f"Could not find '{body.destination}'. Try the nearest town name.")
        dlat, dlon = found[0]["latitude"], found[0]["longitude"]
        dest_name = ", ".join(x for x in (found[0]["name"], found[0]["district"], found[0]["state"]) if x)
    result = estimator.estimate({**body.model_dump(), "origin_lat": olat, "origin_lon": olon, "dest_lat": dlat, "dest_lon": dlon}, body.language)
    result["destination"] = dest_name
    req = TransportRequest(farmer_id=p.id, produce=body.produce, quantity_kg=body.quantity_kg, destination=dest_name,
                           distance_km=result["distance_km"], delivery_date=body.delivery_date, budget_inr=body.budget_inr,
                           estimate=result)
    db.add(req)
    db.commit()
    result["request_id"] = req.id
    return result


@router.post("/transport/requests/{request_id}/submit")
def transport_submit(request_id: int, p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    """Manual workflow: marks the request as ready to share. No provider receives it automatically."""
    req = db.get(TransportRequest, request_id)
    if req is None or req.farmer_id != p.id:
        raise HTTPException(404, "Request not found")
    req.status = "requested"
    db.commit()
    return {"id": req.id, "status": req.status,
            "share_text": f"Transport needed: {req.quantity_kg:.0f} kg {req.produce} to {req.destination} "
                          f"(~{req.distance_km} km){', by ' + req.delivery_date.isoformat() if req.delivery_date else ''}."
                          f"{' Budget ₹' + str(req.budget_inr) + '.' if req.budget_inr else ''} Contact: {p.name or ''}, {p.village or ''}.",
            "note": "No transport provider is connected. Share this text with your FPO, village group or a local operator."}
