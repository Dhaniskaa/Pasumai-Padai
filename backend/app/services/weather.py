"""Open-Meteo client. Values are model forecasts for the grid cell, not field sensor readings."""
from datetime import datetime, timedelta, timezone

import httpx
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import WeatherRecord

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
         "latitude": p["latitude"], "longitude": p["longitude"]}
        for p in r.json().get("results", [])
    ]
