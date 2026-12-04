"""Open-Meteo client. Values are model forecasts for the grid cell, not field sensor readings."""
from datetime import date, datetime, timedelta, timezone

import re

import httpx
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import WeatherRecord
from app.utils.geo import is_in_tamil_nadu

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
CACHE_MINUTES = 30
SOURCE_LABEL = "Open-Meteo forecast (weather model for your area, not a sensor in your field)"


async def get_forecast(db: Session, lat: float, lon: float) -> dict:
    lat, lon = round(lat, 3), round(lon, 3)
    since = datetime.now(timezone.utc) - timedelta(minutes=CACHE_MINUTES)
    cached = db.scalar(
        select(WeatherRecord)
        .where(WeatherRecord.latitude == lat, WeatherRecord.longitude == lon, WeatherRecord.fetched_at >= since)
        .order_by(WeatherRecord.fetched_at.desc())
    )
    if cached:
        return cached.payload

    params = {
        "latitude": lat, "longitude": lon, "timezone": "Asia/Kolkata", "forecast_days": 7,
        "current": "temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m,weather_code",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,"
                 "wind_speed_10m_max,et0_fao_evapotranspiration,relative_humidity_2m_mean",
    }
    try:
        async with httpx.AsyncClient(timeout=12) as client:
            r = await client.get(FORECAST_URL, params=params)
            r.raise_for_status()
            raw = r.json()
    except (httpx.HTTPError, ValueError) as e:
        raise HTTPException(503, f"Weather service unavailable right now ({type(e).__name__}). No weather data is shown rather than a guess.")

    payload = normalise(raw)
    db.add(WeatherRecord(latitude=lat, longitude=lon, payload=payload))
    db.commit()
    return payload


def normalise(raw: dict) -> dict:
    cur, d = raw.get("current", {}), raw.get("daily", {})
    days = [
        {
            "date": d["time"][i],
            "t_max": d["temperature_2m_max"][i], "t_min": d["temperature_2m_min"][i],
            "rain_mm": d["precipitation_sum"][i], "rain_prob": d["precipitation_probability_max"][i],
            "wind_max": d["wind_speed_10m_max"][i], "et0_mm": d["et0_fao_evapotranspiration"][i],
            "humidity_mean": d["relative_humidity_2m_mean"][i],
        }
        for i in range(len(d.get("time", [])))
    ]
    return {
        "source": SOURCE_LABEL,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "current": {
            "time": cur.get("time"), "temperature": cur.get("temperature_2m"),
            "humidity": cur.get("relative_humidity_2m"), "precipitation": cur.get("precipitation"),
            "wind_speed": cur.get("wind_speed_10m"), "weather_code": cur.get("weather_code"),
        },
        "daily": days,
        "alerts": alerts(days),
    }


def alerts(days: list[dict]) -> list[dict]:
    out = []
    for day in days[:3]:
        if (day["rain_prob"] or 0) >= 70 or (day["rain_mm"] or 0) >= 20:
            out.append({"date": day["date"], "kind": "rain",
                        "en": "Heavy rain likely: cover harvested grain, delay spraying and fertiliser.",
                        "ta": "கனமழை வாய்ப்பு: அறுவடை தானியத்தை மூடவும், தெளிப்பு, உரமிடலை ஒத்திவைக்கவும்."})
        if (day["t_max"] or 0) >= 38:
            out.append({"date": day["date"], "kind": "heat",
                        "en": "Very hot day: irrigate early morning or evening; give cattle shade and water.",
                        "ta": "அதிக வெப்பம்: காலை/மாலை நீர் பாய்ச்சவும்; கால்நடைகளுக்கு நிழல், நீர் தரவும்."})
        if (day["wind_max"] or 0) >= 40:
            out.append({"date": day["date"], "kind": "wind",
                        "en": "Strong wind: avoid spraying; tie down tarpaulins; support banana plants.",
                        "ta": "பலத்த காற்று: தெளிப்பு தவிர்க்கவும்; தார்பாலினை கட்டவும்."})
    return out


async def geocode(name: str) -> list[dict]:
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.get(GEOCODE_URL, params={"name": name, "count": 5, "language": "en", "countryCode": "IN"})
            r.raise_for_status()
    except httpx.HTTPError:
        raise HTTPException(503, "Place search unavailable right now. Try GPS or enter the place again later.")
    return [
        {"name": p["name"], "district": p.get("admin2"), "state": p.get("admin1"),
         "latitude": p["latitude"], "longitude": p["longitude"],
         "in_tamil_nadu": bool(is_in_tamil_nadu(p["latitude"], p["longitude"], p.get("admin1"), p.get("admin2")))}
        for p in r.json().get("results", [])
    ]


# ---- GPS -> village and district (reverse geocoding) ------------------------
REVERSE_URL = "https://nominatim.openstreetmap.org/reverse"
_reverse_cache: dict[tuple, dict] = {}


def _district(name: str | None) -> str | None:
    return re.sub(r"\s+district$", "", name.strip(), flags=re.I) if name else None


async def reverse_geocode(lat: float, lon: float) -> dict:
    """Village / town and district of a GPS point, from OpenStreetMap (Nominatim).

    Nominatim allows about one request a second per app; answers are cached per ~100 m.
    """
    key = (round(lat, 3), round(lon, 3))
    if key not in _reverse_cache:
        try:
            async with httpx.AsyncClient(timeout=10, headers={"User-Agent": "AgriMate-AI/1.0 (farm advisory app)"}) as client:
                r = await client.get(REVERSE_URL, params={"lat": lat, "lon": lon, "format": "jsonv2", "zoom": 14,
                                                          "addressdetails": 1, "accept-language": "en"})
                r.raise_for_status()
        except httpx.HTTPError:
            raise HTTPException(503, "Could not find the village name right now. Your GPS point is saved; type the village.")
        a = r.json().get("address") or {}
        place = next((a[k] for k in ("village", "hamlet", "town", "city", "suburb", "municipality", "neighbourhood") if a.get(k)), None)
        dist = _district(a.get("state_district") or a.get("county"))
        st = a.get("state")
        _reverse_cache[key] = {"village": place, "district": dist,
                               "state": st, "latitude": lat, "longitude": lon,
                               "in_tamil_nadu": bool(is_in_tamil_nadu(lat, lon, st, dist)),
                               "source": "OpenStreetMap (Nominatim)"}
    return _reverse_cache[key]


# ---- Expected seasonal rainfall (Crop AI autofill) -----------------------
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
RAIN_WINDOW_DAYS = 90
RAIN_YEARS = 5
_rain_cache: dict[tuple, dict] = {}


async def expected_rainfall(lat: float, lon: float, today: date | None = None) -> dict:
    """Average rainfall of the next 90 days over the last 5 years (Open-Meteo historical weather).

    The crop model's `rainfall` input is seasonal rainfall in mm; the same calendar window in past years
    is the usual way to estimate it before the season starts.
    """
    today = today or date.today()
    key = (round(lat, 2), round(lon, 2), today.isoformat())
    if key in _rain_cache:
        return _rain_cache[key]
    start = date(today.year - RAIN_YEARS, today.month, min(today.day, 28))
    end = today - timedelta(days=6)  # archive lags a few days
    params = {"latitude": round(lat, 3), "longitude": round(lon, 3), "start_date": start.isoformat(),
              "end_date": end.isoformat(), "daily": "precipitation_sum", "timezone": "Asia/Kolkata"}
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.get(ARCHIVE_URL, params=params)
            r.raise_for_status()
            daily = r.json()["daily"]
    except (httpx.HTTPError, ValueError, KeyError) as e:
        raise HTTPException(503, f"Rainfall history unavailable right now ({type(e).__name__}). Enter the expected rainfall yourself.")
    rain = dict(zip(daily["time"], daily["precipitation_sum"]))
    totals = []
    for y in range(1, RAIN_YEARS + 1):
        s = date(today.year - y, today.month, min(today.day, 28))
        days = [(s + timedelta(days=i)).isoformat() for i in range(RAIN_WINDOW_DAYS)]
        vals = [rain.get(d) for d in days]
        if sum(v is not None for v in vals) >= RAIN_WINDOW_DAYS * 0.9:
            totals.append(sum(v or 0 for v in vals))
    if not totals:
        raise HTTPException(503, "Not enough rainfall history for this place. Enter the expected rainfall yourself.")
    out = {"rainfall_mm": round(sum(totals) / len(totals)), "years": len(totals), "window_days": RAIN_WINDOW_DAYS,
           "min_mm": round(min(totals)), "max_mm": round(max(totals)),
           "source": f"Open-Meteo historical weather: average of the next {RAIN_WINDOW_DAYS} days in the last {len(totals)} years"}
    _rain_cache[key] = out
    return out
