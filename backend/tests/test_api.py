"""API tests against the real PostgreSQL database in backend/.env (run `alembic upgrade head` first).

Outside services are stubbed so results are deterministic: Open-Meteo forecast/geocoding and the
Anthropic API key (forced empty -> offline mode). Each test user is deleted afterwards.
"""
import io
import secrets
from datetime import date

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import delete

from app.core.config import get_settings
from app.database.session import SessionLocal
from app.main import app
from app.models import User
from app.services import market
from app.services import weather as weather_service
from tests.test_logic import ROWS, wx

PHONES = []


@pytest.fixture(autouse=True)
def stubs(monkeypatch):
    async def fake_forecast(db, lat, lon):
        return wx(rain_prob=80, rain_mm=25, hum=82)

    async def fake_geocode(name):
        return [{"name": "Dindigul", "district": "Dindigul", "state": "Tamil Nadu", "latitude": 10.365, "longitude": 77.980}]

    monkeypatch.setattr(weather_service, "get_forecast", fake_forecast)
    monkeypatch.setattr(weather_service, "geocode", fake_geocode)
    monkeypatch.setattr(get_settings(), "anthropic_api_key", "")
    monkeypatch.setattr(market, "records", lambda wait=0: ROWS)
    yield


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c
    with SessionLocal() as db:
        db.execute(delete(User).where(User.phone.in_(PHONES)))
        db.commit()


def signup(client):
    phone = "9" + "".join(secrets.choice("0123456789") for _ in range(9))
    PHONES.append(phone)
    r = client.post("/api/auth/register", json={"phone": phone, "password": "test-pass-1"})
    assert r.status_code == 201, r.text
    return phone, {"Authorization": f"Bearer {r.json()['token']}"}


def test_health(client):
    r = client.get("/api/health").json()
    assert r["database"] == "ok"


def test_auth_flow(client):
    phone, h = signup(client)
    assert client.post("/api/auth/register", json={"phone": phone, "password": "test-pass-1"}).status_code == 409
    assert client.post("/api/auth/login", json={"phone": phone, "password": "wrong-pass"}).status_code == 401
    ok = client.post("/api/auth/login", json={"phone": phone, "password": "test-pass-1"}).json()
    assert ok["onboarded"] is False
    assert client.get("/api/farmer/profile").status_code == 401
    assert client.get("/api/farmer/profile", headers={"Authorization": "Bearer junk"}).status_code == 401


def test_profile_onboarding_saves_all_tables(client):
    _, h = signup(client)
    body = {"is_farmer": True, "name": "Test Farmer", "language": "ta", "village": "Test village", "district": "Madurai",
            "latitude": 9.925, "longitude": 78.12, "area_acres": 2.5, "soil_type": "red", "soil_quality": "average",
            "groundwater": "moderate", "water_source": "borewell", "irrigation_method": "flood", "budget_inr": 60000,
            "has_tractor": False, "has_cattle": True, "experience_years": 12, "nitrogen": 60}
    p = client.put("/api/farmer/profile", json=body, headers=h).json()
    assert p["onboarded"] and p["area_acres"] == 2.5 and p["soil_type"] == "red" and p["nitrogen"] == 60 and p["ph"] is None
    assert client.put("/api/farmer/profile", json={"ph": 20}, headers=h).status_code == 422
    assert client.put("/api/farmer/profile", json={"soil_type": "moon"}, headers=h).status_code == 422


@pytest.fixture(scope="module")
def farmer(client):
    _, h = signup(client)
    client.put("/api/farmer/profile", json={"name": "Demo", "latitude": 9.925, "longitude": 78.12, "area_acres": 2,
                                            "soil_type": "clay_loam", "groundwater": "good", "water_source": "canal",
                                            "irrigation_method": "flood", "budget_inr": 80000}, headers=h)
    return h


def test_crop_recommend_without_model_is_503(client, farmer, tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "models_dir", str(tmp_path))
    r = client.post("/api/crops/recommend", json={"rainfall": 200, "temperature": 28, "humidity": 80}, headers=farmer)
    assert r.status_code == 503 and "train_crop_model" in r.json()["detail"]


def test_disease_validation_and_503(client, farmer, tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "models_dir", str(tmp_path))
    bad = client.post("/api/disease/detect", files={"image": ("x.txt", b"hello", "text/plain")}, headers=farmer)
    assert bad.status_code == 415
    buf = io.BytesIO(); Image.new("RGB", (300, 300), (30, 120, 30)).save(buf, "JPEG")
    r = client.post("/api/disease/detect", files={"image": ("leaf.jpg", buf.getvalue(), "image/jpeg")}, headers=farmer)
    assert r.status_code == 503


def test_weather_irrigation_storage(client, farmer):
    assert client.get("/api/weather/current", headers=farmer).json()["current"] is not None
    irr = client.post("/api/irrigation/advice", json={"crop": "rice", "stage": "mid", "language": "ta"}, headers=farmer).json()
    assert irr["decision"] == "skip_rain" and "சென்சார்" in irr["label"]
    st = client.post("/api/storage/analyze", json={"grain": "paddy", "quantity_kg": 1500, "moisture_pct": 17, "storage_space": "open_yard"}, headers=farmer).json()
    assert st["risk_level"] == "high"
    near = client.get("/api/storage/nearby", headers=farmer).json()
    assert near["items"] == [] or all(i["source"] for i in near["items"])


def test_transport_estimate_and_request(client, farmer):
    r = client.post("/api/transport/estimate", json={"produce": "paddy", "quantity_kg": 2000, "destination": "Dindigul", "budget_inr": 5000}, headers=farmer).json()
    assert r["destination"].startswith("Dindigul") and r["live_providers"] == 0 and r["options"]
    s = client.post(f"/api/transport/requests/{r['request_id']}/submit", headers=farmer).json()
    assert s["status"] == "requested" and "No transport provider" in s["note"]


def test_schemes(client, farmer):
    all_ = client.get("/api/schemes?lang=ta").json()
    assert len(all_["items"]) >= 10 and all(s["official_source"].startswith("https://") for s in all_["items"])
    el = client.get("/api/schemes/eligible", headers=farmer).json()["items"]
    keys = {s["key"] for s in el}
    assert {"pm_kisan", "pmksy_pdmc"} <= keys


def test_schedule_flow(client, farmer):
    assert client.post("/api/schedule", json={"crop": "rice", "sowing_date": date.today().isoformat()}, headers=farmer).status_code == 201
    s = client.get("/api/schedule?lang=en", headers=farmer).json()
    assert s["schedule"]["crop"] == "rice" and s["today"]
    task = s["today"][0]
    assert client.post("/api/schedule/tasks/complete", json={"task_id": task["id"]}, headers=farmer).json()["completed"]
    assert client.get("/api/schedule", headers=farmer).json()["schedule"]["done"] == 1
    # rain probability 80% in the stub -> weather-sensitive sowing task flagged
    assert any(t["weather_warning"] for t in s["today"] if t["stage"] == "sowing")


def test_cattle_flow_and_isolation(client, farmer):
    c = client.post("/api/cattle", json={"cattle_type": "cow", "count": 2, "vet_phone": "9876543210"}, headers=farmer).json()
    cid = c["id"]
    c = client.post(f"/api/cattle/{cid}/reminders", json={"kind": "vaccination", "title": "FMD vaccine", "due_date": "2026-12-20"}, headers=farmer).json()
    assert c["reminders"][0]["title"] == "FMD vaccine"
    c = client.post(f"/api/cattle/{cid}/milk", json={"day": "2026-12-03", "litres": 7.5}, headers=farmer).json()
    assert c["milk"][0]["litres"] == 7.5
    _, other = signup(client)
    assert client.post(f"/api/cattle/{cid}/milk", json={"day": "2026-12-03", "litres": 1}, headers=other).status_code == 404
    assert client.delete(f"/api/cattle/{cid}", headers=other).status_code == 404
    assert client.patch(f"/api/cattle/{cid}", json={"count": 3}, headers=other).status_code == 404
    c = client.patch(f"/api/cattle/{cid}", json={"count": 3, "output_qty": 10, "sale_price_inr": 40}, headers=farmer).json()
    assert c["count"] == 3 and c["economics"]["income_month_inr"] == 3 * 10 * 30 * 40
    c = client.patch(f"/api/cattle/{cid}", json={"output_qty": None}, headers=farmer).json()
    assert c["output_qty"] is None and c["count"] == 3 and c["sale_price_inr"] == 40
    client.post("/api/cattle", json={"cattle_type": "fish", "count": 500}, headers=farmer)
    lst = client.get("/api/cattle", headers=farmer).json()
    fish = next(i for i in lst["items"] if i["cattle_type"] == "fish")
    assert fish["economics"]["price_source"] == "mandi" and lst["summary"]["manure"]["sustainability"]["score"] > 0
    assert client.post("/api/cattle", json={"cattle_type": "dragon"}, headers=farmer).status_code == 422
    assert client.delete(f"/api/cattle/{cid}", headers=farmer).status_code == 204
    prof = client.put("/api/farmer/profile", json={"has_cattle": True, "livestock_kinds": ["goat", "hen", "goat"]}, headers=farmer).json()
    assert {"goat", "hen", "fish"} <= set(prof["livestock_kinds"])
    client.put("/api/farmer/profile", json={"livestock_kinds": ["goat"]}, headers=farmer)
    assert sum(i["cattle_type"] == "goat" for i in client.get("/api/cattle", headers=farmer).json()["items"]) == 1
    types = client.get("/api/livestock/types?lang=ta").json()["types"]
    assert {t["key"] for t in types} >= {"cow", "goat", "sheep", "buffalo", "hen", "fish", "pig", "other"}


def test_assistant_offline_fallback_is_labelled(client, farmer):
    r = client.post("/api/assistant/voice", json={"question": "En nel payirukku eppo thanni vidanum?", "language": "ta"}, headers=farmer).json()
    assert r["mode"] == "offline" and r["answer"].startswith("ஆஃப்லைன்") and r["sources"]
    h = client.get("/api/assistant/history", headers=farmer).json()
    assert h[0]["mode"] == "offline"


def test_sustainable(client):
    r = client.get("/api/sustainable?lang=ta").json()
    assert any(x["key"] == "neem" for x in r["items"])


def test_assistant_attachments(client, farmer):
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), "green").save(buf, "JPEG")
    files = [("files", ("leaf.jpg", buf.getvalue(), "image/jpeg")), ("files", ("soil.csv", b"n,p,k\n40,20,30\n", "text/csv"))]
    r = client.post("/api/assistant/ask", data={"question": "What is wrong with this leaf?", "language": "en"}, files=files, headers=farmer)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["mode"] == "offline" and "leaf.jpg" in j["answer"] and [a["name"] for a in j["attachments"]] == ["leaf.jpg", "soil.csv"]
    assert client.post("/api/assistant/ask", data={"question": "x"}, files=[("files", ("a.exe", b"MZ", "application/octet-stream"))], headers=farmer).status_code == 415
    assert client.post("/api/assistant/ask", data={"question": "x"}, files=[("files", (f"{i}.txt", b"a", "text/plain")) for i in range(5)], headers=farmer).status_code == 422
    assert client.post("/api/assistant/ask", data={"question": "x", "language": "fr"}, headers=farmer).status_code == 422
    assert client.post("/api/assistant/ask", data={"question": "no files"}, headers=farmer).json()["attachments"] == []
