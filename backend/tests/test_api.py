"""API tests against the real PostgreSQL database in backend/.env (run `alembic upgrade head` first).

Outside services are stubbed so results are deterministic: Open-Meteo forecast/geocoding and the
Anthropic API key (forced empty -> offline mode). Each test user is deleted afterwards.
"""
import io
import json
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
    monkeypatch.setattr(get_settings(), "ollama_url", "")
    monkeypatch.setattr(market, "records", lambda wait=0: ROWS)
    yield


@pytest.fixture(scope="module")
def client():
    s = get_settings()
    key, s.data_gov_in_api_key = s.data_gov_in_api_key, ""  # app startup must not download real mandi prices
    with TestClient(app) as c:
        yield c
    s.data_gov_in_api_key = key
    with SessionLocal() as db:
        db.execute(delete(User).where(User.phone.in_(PHONES)))
        db.commit()


def signup(client):
    phone = "9" + "".join(secrets.choice("0123456789") for _ in range(9))
    PHONES.append(phone)
    otp_res = client.post("/api/auth/otp/send", json={"phone": phone})
    assert otp_res.status_code == 200, otp_res.text
    code = otp_res.json()["demo_otp"]
    assert len(code) == 4 and code.isdigit()
    ver_res = client.post("/api/auth/otp/verify", json={"phone": phone, "otp": code})
    assert ver_res.status_code == 200, ver_res.text
    vtok = ver_res.json()["verification_token"]
    r = client.post("/api/auth/register", json={"phone": phone, "password": "Test-pass-1", "verification_token": vtok})
    assert r.status_code == 201, r.text
    return phone, {"Authorization": f"Bearer {r.json()['token']}"}


def test_health(client):
    r = client.get("/api/health").json()
    assert r["database"] == "ok"


def test_auth_flow(client):
    phone, h = signup(client)
    assert client.post("/api/auth/otp/send", json={"phone": phone}).status_code == 409
    fresh = "9" + "".join(secrets.choice("0123456789") for _ in range(9))
    PHONES.append(fresh)
    s = client.post("/api/auth/otp/send", json={"phone": fresh}).json()
    bad_otp = "0000" if s["demo_otp"] != "0000" else "9999"
    assert client.post("/api/auth/otp/verify", json={"phone": fresh, "otp": bad_otp}).status_code == 400
    vtok = client.post("/api/auth/otp/verify", json={"phone": fresh, "otp": s["demo_otp"]}).json()["verification_token"]
    assert client.post("/api/auth/register", json={"phone": fresh, "password": "weak", "verification_token": vtok}).status_code == 422
    assert client.post("/api/auth/register", json={"phone": fresh, "password": "Test-pass-1", "verification_token": "bad-token-000"}).status_code == 400
    assert client.post("/api/auth/login", json={"phone": phone, "password": "wrong-pass"}).status_code == 401
    ok = client.post("/api/auth/login", json={"phone": phone, "password": "Test-pass-1"}).json()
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


def test_assistant_documents_persist_and_offline_reading(client):
    _, h = signup(client)
    assert client.get("/api/assistant/status").json()["online"] is False  # tests force the key empty
    report = b"Soil test report. Nitrogen is low at 180 kg per hectare. Phosphorus is medium. Potassium is high at 320 kg per hectare."
    r = client.post("/api/assistant/documents", files=[("files", ("soil_report.txt", report, "text/plain"))], headers=h)
    assert r.status_code == 201 and r.json()["items"][0]["readable_offline"]
    # a later question, with no new upload, still uses the saved document
    j = client.post("/api/assistant/chat", json={"question": "What does my report say about potassium?", "language": "en"}, headers=h).json()
    assert j["mode"] == "offline" and j["documents_used"] == ["soil_report.txt"] and "320" in j["answer"]
    doc_id = client.get("/api/assistant/documents", headers=h).json()["items"][0]["id"]
    _, other = signup(client)
    assert client.delete(f"/api/assistant/documents/{doc_id}", headers=other).status_code == 404
    assert client.delete(f"/api/assistant/documents/{doc_id}", headers=h).status_code == 204
    assert client.get("/api/assistant/documents", headers=h).json()["items"] == []
    many = [("files", (f"{i}.txt", b"note", "text/plain")) for i in range(4)]
    assert client.post("/api/assistant/documents", files=many, headers=h).status_code == 201
    assert client.post("/api/assistant/documents", files=many[:2], headers=h).status_code == 422  # keeps at most 5


def test_assistant_online_path_sends_documents_to_claude(client, monkeypatch):
    """No real API call: a fake client records the request and returns a canned answer."""
    from types import SimpleNamespace
    from app.ai.assistant import service
    sent = {}

    class FakeMessages:
        async def create(self, **kw):
            sent.update(kw)
            return SimpleNamespace(stop_reason="end_turn", model=kw["model"], content=[
                SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text="Your report shows low nitrogen.")])

    class FakeClient:
        def __init__(self, **kw):
            self.beta = SimpleNamespace(messages=FakeMessages())

        async def close(self):
            pass

    monkeypatch.setattr(get_settings(), "anthropic_api_key", "test-key")
    monkeypatch.setattr(service.anthropic, "AsyncAnthropic", FakeClient)
    _, h = signup(client)
    client.post("/api/assistant/documents", files=[("files", ("report.pdf", b"%PDF-1.4 fake", "application/pdf"))], headers=h)
    j = client.post("/api/assistant/chat", json={"question": "Summarise my report", "language": "en"}, headers=h).json()
    assert j["mode"] == "llm" and j["answer"] == "Your report shows low nitrogen." and client.get("/api/assistant/status").json()["online"]
    last = sent["messages"][-1]["content"]
    assert last[0]["type"] == "document" and last[0]["source"]["media_type"] == "application/pdf" and last[-1]["type"] == "text"
    assert sent["model"] == get_settings().anthropic_model and sent["fallbacks"] == "default" and "thinking" not in sent
    # history from the first answer is sent with the next question
    client.post("/api/assistant/chat", json={"question": "And potassium?", "language": "en"}, headers=h)
    assert sent["messages"][0] == {"role": "user", "content": "Summarise my report"}


def test_wdra_warehouses_load_and_nearby_filters(client, farmer, tmp_path):
    from app.models import StorageFacility
    from app.services import facilities
    src = "WDRA registered warehouses list (test), fetched 2026-12-04"
    head = "whm_name,name,wh_id,address,district,state,capacity_tonnes,registered_on,valid_until,contact,status,remarks,latitude,longitude,location_precision,source\n"
    rows = [
        f"Melur PACCS,Melur PACCS godown,T-1,Main Road Melur,TestDistrictX,TAMIL NADU,500,2025-01-01,2030-01-01,9000000001,Active,,9.93,78.13,town,\"{src}\"",
        f"Old PACCS,Old godown,T-2,Street,TestDistrictX,TAMIL NADU,100,2020-01-01,2030-01-01,9000000002,Inactive,,9.94,78.12,town,\"{src}\"",
        f"Expired PACCS,Expired godown,T-3,Street,TestDistrictX,TAMIL NADU,100,2015-01-01,2020-01-01,9000000003,Active,,9.95,78.12,district,\"{src}\"",
        f"No place,No place godown,T-4,Street,TestDistrictX,TAMIL NADU,100,2025-01-01,2030-01-01,,Active,,,,,\"{src}\"",
    ]
    (tmp_path / "wdra_test.csv").write_text(head + "\n".join(rows) + "\n", encoding="utf-8")
    try:
        with SessionLocal() as db:
            assert facilities.load_wdra(db, tmp_path) == 3  # the row without a location is skipped
            assert facilities.load_wdra(db, tmp_path) == 0  # unchanged file is not reloaded
        near = client.get("/api/storage/nearby?radius_km=20", headers=farmer).json()
        ids = {i.get("registration_id") for i in near["items"]}
        assert "T-1" in ids and not ids & {"T-2", "T-3"}
        t1 = next(i for i in near["items"] if i.get("registration_id") == "T-1")
        assert t1["capacity_tonnes"] == 500 and t1["valid_until"] == "2030-01-01" and t1["location_precision"] == "town" and near["location_note"]
    finally:
        with SessionLocal() as db:
            db.execute(delete(StorageFacility).where(StorageFacility.source == src))
            db.commit()


def test_assistant_local_ollama_answers_with_documents(client, monkeypatch):
    """No real Ollama: a mock transport plays the local server and records the request."""
    import httpx
    from app.ai.assistant import service
    sent, up = {}, {"running": True}

    def handler(request):
        if not up["running"]:
            raise httpx.ConnectError("refused", request=request)
        path = request.url.path
        if path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "gemma3:4b"}]})
        if path == "/api/show":
            return httpx.Response(200, json={"capabilities": ["completion", "vision"]})
        sent.update(json.loads(request.content))
        return httpx.Response(200, json={"model": "gemma3:4b", "done_reason": "stop",
                                         "message": {"role": "assistant", "content": "<think>soil</think>Apply gypsum."}})

    real = httpx.AsyncClient

    class MockClient(real):
        def __init__(self, **kw):
            super().__init__(transport=httpx.MockTransport(handler), **kw)

    monkeypatch.setattr(service.httpx, "AsyncClient", MockClient)
    monkeypatch.setattr(service, "_vision", {})
    monkeypatch.setattr(get_settings(), "ollama_url", "http://ollama.test")
    _, h = signup(client)
    st = client.get("/api/assistant/status").json()
    assert st["online"] and st["provider"] == "ollama" and st["model"] == "gemma3:4b"
    client.post("/api/assistant/documents", headers=h, files=[
        ("files", ("card.txt", b"Soil Health Card. pH 8.4, alkaline.", "text/plain")),
        ("files", ("leaf.png", b"fake png bytes", "image/png"))])
    j = client.post("/api/assistant/chat", json={"question": "What is my soil pH?", "language": "en"}, headers=h).json()
    assert j["mode"] == "llm" and j["provider"] == "ollama" and j["answer"] == "Apply gypsum."
    user = sent["messages"][-1]
    assert sent["messages"][0]["role"] == "system" and sent["stream"] is False
    assert "pH 8.4" in user["content"] and "What is my soil pH?" in user["content"] and len(user["images"]) == 1
    # Ollama stopped: status says why, and the answer falls back to offline
    up["running"] = False
    st = client.get("/api/assistant/status").json()
    assert not st["online"] and "not running" in st["reason"]
    j = client.post("/api/assistant/chat", json={"question": "What is my soil pH?", "language": "en"}, headers=h).json()
    assert j["mode"] == "offline" and "not running" in j["reason"] and "8.4" in j["answer"]


def test_gps_point_gives_village_and_district(client, monkeypatch):
    """No real call to OpenStreetMap: a mock transport answers like Nominatim."""
    import httpx
    seen = {}

    def handler(request):
        seen.update(dict(request.url.params), agent=request.headers.get("user-agent"))
        return httpx.Response(200, json={"address": {"village": "Thirumangalam", "county": "Thirumangalam",
                                                     "state_district": "Madurai District", "state": "Tamil Nadu"}})

    real = httpx.AsyncClient

    class MockClient(real):
        def __init__(self, **kw):
            super().__init__(transport=httpx.MockTransport(handler), **kw)

    monkeypatch.setattr(weather_service.httpx, "AsyncClient", MockClient)
    monkeypatch.setattr(weather_service, "_reverse_cache", {})
    j = client.get("/api/farmer/where", params={"lat": 9.8216, "lon": 77.9888}).json()
    assert j["village"] == "Thirumangalam" and j["district"] == "Madurai" and j["state"] == "Tamil Nadu" and j["in_tamil_nadu"] is True
    assert seen["lat"] == "9.8216" and seen["agent"].startswith("AgriMate")
    assert client.get("/api/farmer/where", params={"lat": 95, "lon": 77}).status_code == 422
    assert client.get("/api/farmer/verify-location", params={"lat": 9.925, "lon": 78.12}).json()["in_tamil_nadu"] is True
    assert client.get("/api/farmer/verify-location", params={"lat": 12.9716, "lon": 77.5946}).json()["in_tamil_nadu"] is False


def test_market_today_prices_and_profit_per_crop(client):
    _, h = signup(client)
    client.put("/api/farmer/profile", json={"district": "Dindigul", "area_acres": 2}, headers=h)
    j = client.get("/api/crops/market", headers=h).json()
    assert j["items"] and j["area_acres"] == 2
    first = j["items"][0]
    assert first["price"]["modal_inr_per_quintal"] > 0 and first["profit"]["area_acres"] == 2
    # seasonal crops come before tree crops, and each group is sorted by expected profit
    flags = [x["perennial"] for x in j["items"]]
    assert flags == sorted(flags)
    seasonal = [x["profit"]["profit_mid_inr"] for x in j["items"] if not x["perennial"]]
    assert seasonal == sorted(seasonal, reverse=True)
