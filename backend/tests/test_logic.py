"""Unit tests for advisory logic. No database, network or real dataset needed.

The crop pipeline test trains on a tiny SYNTHETIC frame written to a temp dir purely to
exercise the code path; it is never saved under models/ and says nothing about accuracy.
"""
import io

import numpy as np
import pandas as pd
import pytest
from PIL import Image

from app.ai.assistant import retrieval
from app.ai.budget import pipeline as budget_pipeline
from app.ai.crop_recommendation import advisor, pipeline, plan
from app.ai.soil_nutrients import pipeline as soil_pipeline
from app.ai.disease_detection import predictor
from app.ai.grain_storage import analyzer
from app.ai.irrigation import advisor as irrigation
from app.ai.transport import estimator
from app.services import knowledge
from app.services.weather import alerts, normalise


def wx(rain_prob=10, rain_mm=0.0, et0=5.0, hum=60, tmax=33):
    days = [{"date": f"2026-12-0{i + 3}", "t_max": tmax, "t_min": 22, "rain_mm": rain_mm, "rain_prob": rain_prob,
             "wind_max": 12, "et0_mm": et0, "humidity_mean": hum} for i in range(7)]
    return {"source": "test", "fetched_at": "2026-12-03T00:00:00Z", "current": {"temperature": 30}, "daily": days, "alerts": []}


def test_weather_normalise_and_alerts():
    raw = {"current": {"temperature_2m": 30, "relative_humidity_2m": 70},
           "daily": {"time": ["2026-12-03"], "temperature_2m_max": [39], "temperature_2m_min": [24], "precipitation_sum": [25],
                     "precipitation_probability_max": [80], "wind_speed_10m_max": [10], "et0_fao_evapotranspiration": [4.2],
                     "relative_humidity_2m_mean": [75]}}
    n = normalise(raw)
    assert n["current"]["temperature"] == 30 and n["daily"][0]["et0_mm"] == 4.2
    kinds = {a["kind"] for a in alerts(n["daily"])}
    assert kinds == {"rain", "heat"}


def test_irrigation_rice_dry_soil_needs_water():
    r = irrigation.advise({"crop": "rice", "stage": "mid", "soil_moisture": "dry", "irrigation_method": "flood"}, wx(), "en")
    # Kc mid 1.20 x ET0 5 x 3 days = 18 mm net; / 0.60 = 30 mm gross
    assert r["decision"] == "irrigate_now"
    assert r["water_need_mm_3days"] == pytest.approx(30.0, abs=0.1)
    assert r["litres_per_acre_3days"] == round(30.0 * 4046.86)
    assert "No soil sensor" in r["label"]


def test_irrigation_skips_for_rain_and_wet():
    assert irrigation.advise({"crop": "maize", "stage": "mid"}, wx(rain_prob=90, rain_mm=30), "en")["decision"] == "skip_rain"
    assert irrigation.advise({"crop": "maize", "soil_moisture": "wet"}, wx(), "ta")["decision"] == "skip_wet"


def test_irrigation_crop_without_kc_gives_no_number():
    r = irrigation.advise({"crop": "coconut"}, wx(), "en")
    assert r["water_need_mm_3days"] is None


def test_storage_high_risk_wet_grain_rain_open_yard():
    r = analyzer.analyze({"grain": "paddy", "quantity_kg": 2000, "moisture_pct": 18, "storage_space": "open_yard"}, wx(rain_prob=85, hum=85), "en")
    assert r["risk_level"] == "high"
    assert r["safe_moisture_pct"] == 14
    assert r["bags_50kg"] == 40
    hermetic = next(o for o in r["options"] if o["key"] == "hermetic_bags")
    assert hermetic["estimated_cost_inr"] == [120 * 40, 250 * 40]


def test_storage_low_risk_dry_grain_with_platform():
    r = analyzer.analyze({"grain": "maize", "quantity_kg": 500, "moisture_pct": 12, "existing_facilities": ["platform"]}, wx(), "ta")
    assert r["risk_level"] == "low"
    assert all(o["key"] != "raised_platform" for o in r["options"])


def test_storage_without_weather_is_labelled():
    r = analyzer.analyze({"grain": "pulses", "quantity_kg": 100}, None, "en")
    assert any("Weather unavailable" in f for f in r["factors"])


def test_transport_estimate_math():
    # Madurai -> Dindigul, about 51 km straight line x 1.3 road factor
    r = estimator.estimate({"quantity_kg": 3000, "origin_lat": 9.925, "origin_lon": 78.120, "dest_lat": 10.365, "dest_lon": 77.980, "budget_inr": 2000}, "en")
    mini = next(o for o in r["options"] if o["key"] == "mini_goods")
    assert mini["trips"] == 3
    assert 64 < r["distance_km"] < 69
    tractor = next(o for o in r["options"] if o["key"] == "tractor_trailer")
    assert tractor["suitable"] is False  # > 40 km
    assert "ESTIMATE ONLY" in r["label"]


def test_retrieval_tanglish_and_tamil():
    assert retrieval.search("En nel payirukku eppo thanni vidanum?")[0]["id"] == "crop:rice"
    assert any(h["id"].startswith("scheme:") for h in retrieval.search("Enakku government subsidy kidaikkuma?"))
    assert any(h["id"].startswith("storage") for h in retrieval.search("மழையில் தானியம் சேமிப்பு"))


def test_crop_advisor_penalises_unsuited_crop():
    top = [{"crop": "apple", "probability": 0.6}, {"crop": "rice", "probability": 0.3}]
    r = advisor.advise(top, {"area_acres": 2, "soil_type": "clay_loam", "groundwater": "good"}, "en")
    assert r["recommended"][0]["crop"] == "rice"
    assert r["recommended"][0]["estimated_cost_inr"] == [50000, 80000]  # no budget model: knowledge-base range x area
    assert r["recommended"][0]["budget"] is None


def test_crop_advisor_uses_calculated_budget():
    fake = {"range_inr": [60000, 70000], "total_inr": 65000}
    r = advisor.advise([{"crop": "rice", "probability": 0.9}], {"area_acres": 2}, "en", lambda crop: fake)
    assert r["recommended"][0]["estimated_cost_inr"] == [60000, 70000] and r["recommended"][0]["budget"] == fake


def test_budget_pipeline_code_path(tmp_path):
    # SYNTHETIC frame only to exercise the code path; per-acre cost: rice 30,000, ragi 12,000.
    rng = np.random.default_rng(0)
    rows = []
    for crop, per_acre in {"rice": 30000, "ragi": 12000}.items():
        for _ in range(40):
            heads = per_acre * np.array([0.1, 0.2, 0.35, 0.15, 0.1, 0.1]) * rng.normal(1, 0.02, 6)
            rows.append({"crop": crop, "area_acres": rng.uniform(0.5, 5), "soil_type": "red", "soil_quality": "average",
                         "water_source": "borewell", "irrigation_method": "flood", "has_tractor": "no",
                         **dict(zip(budget_pipeline.COMPONENTS, heads))})
    csv = tmp_path / "crop_budget.csv"
    pd.DataFrame(rows).to_csv(csv, index=False)
    m = budget_pipeline.train(csv, tmp_path / "out")
    assert m["rows"] == 80 and m["synthetic_dataset"]
    # Profile-style input: bool tractor, missing soil quality.
    b = budget_pipeline.estimate(tmp_path / "out" / budget_pipeline.MODEL_FILENAME, "rice",
                                 {"area_acres": 2, "soil_type": "red", "water_source": "borewell", "has_tractor": False})
    assert 55000 <= b["total_inr"] <= 65000 and b["range_inr"][0] <= b["total_inr"] <= b["range_inr"][1]
    assert abs(sum(b["breakdown_inr"].values()) - b["total_inr"]) <= 600 and set(b["breakdown_inr"]) >= {"seed", "labour"}
    budget_pipeline.clear_cache()


def test_crop_pipeline_code_path(tmp_path):
    rng = np.random.default_rng(0)
    rows = []
    for label, base in {"rice": 80, "maize": 20}.items():
        for _ in range(30):
            rows.append([base + rng.normal(0, 3), 40, 40, 25, 80, 6.5, base * 2, label])
    csv = tmp_path / "Crop_recommendation.csv"
    pd.DataFrame(rows, columns=pipeline.FEATURES + ["label"]).to_csv(csv, index=False)
    m = pipeline.train(csv, tmp_path / "out")
    assert m["rows"] == 60 and (tmp_path / "out" / pipeline.MODEL_FILENAME).exists()
    top, version = pipeline.predict_top(tmp_path / "out" / pipeline.MODEL_FILENAME, {"N": None, "P": 40, "K": 40, "temperature": 25, "humidity": 80, "ph": 6.5, "rainfall": 160})
    assert top[0]["crop"] == "rice" and version.startswith("rf-")
    pipeline.clear_cache()


def test_crop_pipeline_missing_dataset_message(tmp_path):
    with pytest.raises(FileNotFoundError, match="Kaggle"):
        pipeline.load_dataset(tmp_path / "nope.csv")


def test_disease_preprocess_validates():
    buf = io.BytesIO()
    Image.new("RGB", (300, 200), (40, 120, 40)).save(buf, "JPEG")
    x = predictor.preprocess(buf.getvalue())
    assert x.shape == (1, 224, 224, 3) and -1.0 <= x.min() and x.max() <= 1.0
    with pytest.raises(predictor.InvalidImage):
        predictor.preprocess(b"not an image")


def test_disease_explain_uncertain_and_confident():
    unsure = predictor.explain({"status": "uncertain", "top": [{"label": "Tomato___Early_blight", "probability": 0.41}, {"label": "Tomato___healthy", "probability": 0.38}]}, "en")
    assert "result" not in unsure and "not sure" in unsure["message"]
    sure = predictor.explain({"status": "confident", "top": [{"label": "Tomato___Early_blight", "probability": 0.93}, {"label": "Tomato___healthy", "probability": 0.03}]}, "ta")
    assert sure["result"]["disease"] == "முன் கருகல்"
    assert "No pesticide" in sure["result"]["treatment_policy"]


def test_knowledge_integrity():
    kb = knowledge.load("diseases")
    assert len(kb["classes"]) == 38 and all(c["kind"] in kb["kinds"] for c in kb["classes"].values())
    for s in knowledge.load("schemes")["schemes"]:
        assert s["official_source"].startswith("https://") and s["last_verified"] is None
    for c in knowledge.crops().values():
        assert c["suitability"] in advisor.SUIT_FACTOR


def test_irrigation_dry_soil_with_rain_coming_is_light():
    r = irrigation.advise({"crop": "rice", "stage": "mid", "soil_moisture": "dry"}, wx(rain_prob=90, rain_mm=30), "en")
    assert r["decision"] == "irrigate_light"


def test_soil_pipeline_cleans_and_predicts(tmp_path):
    # SYNTHETIC frame to exercise the code path: red soil N ~30, black soil N ~60; one dirty P value.
    rng = np.random.default_rng(1)
    rows = [{"state": "Tamil Nadu", "soil_type": soil, "N": n + rng.normal(0, 2), "P": "25", "K": 40, "ph": ph}
            for soil, n, ph in (("Red", 30, 6.2), ("Black", 60, 7.8)) for _ in range(40)]
    rows.append({"state": "Tamil Nadu", "soil_type": "Red", "N": 30, "P": " v", "K": 40, "ph": 6.2})
    csv = tmp_path / "soil.csv"
    pd.DataFrame(rows).to_csv(csv, index=False)
    m = soil_pipeline.train(csv, tmp_path / "out")
    assert m["preprocessing"]["non_numeric_dropped"] == 1 and m["preprocessing"]["rows_used"] == 80
    path = tmp_path / "out" / soil_pipeline.MODEL_FILENAME
    red, black = soil_pipeline.estimate(path, "Tamil Nadu", "red"), soil_pipeline.estimate(path, "Tamil Nadu", "black")
    assert 25 <= red["nitrogen"] <= 35 and 55 <= black["nitrogen"] <= 65 and black["ph"] > red["ph"]
    assert soil_pipeline.estimate(path, None, "clay_loam")["based_on"]["state"] == "Tamil Nadu"  # unknown soil class still answers
    soil_pipeline.clear_cache()


def test_crop_plan_steps_schemes_loan():
    info = knowledge.crop("rice")
    farmer = {"is_farmer": True, "area_acres": 2, "water_source": "borewell", "irrigation_method": "flood", "has_tractor": False}
    steps = plan.steps(info, "en")
    assert steps[0]["day"] < 0 and steps[-1]["day"] == sum(info["duration_days"]) // 2
    keys = [s["key"] for s in plan.schemes("rice", info, farmer, True, "en")]
    assert "enam" in [s["key"] for s in plan.schemes("cotton", knowledge.crop("cotton"), farmer, False, "en")]
    assert keys[:2] == ["pmfby", "soil_health_card"] and "smam" in keys and len(keys) <= plan.MAX_SCHEMES
    loan = plan.loan(info, 64_300, "en")
    kcc = next(o for o in loan["options"] if o["key"] == "kcc")
    assert loan["amount_inr"] == 65_000 and kcc["interest_if_prompt_inr"] < kcc["interest_if_late_inr"]
    assert not kcc["collateral_may_be_needed"] and plan.loan(info, 250_000, "en")["options"][0]["collateral_may_be_needed"]


def test_advisor_shows_six_suitable_crops():
    top = [{"crop": c, "probability": 0.1} for c in ["apple", "rice", "maize", "ragi", "mungbean", "blackgram", "banana", "cotton", "groundnut"]]
    r = advisor.advise(top, {"area_acres": 1, "soil_type": "red"}, "en")
    assert len(r["recommended"]) == 6 and all(c["suitability"] != "not_suited" and c["soil_fit"] is not False for c in r["recommended"])


ROWS = [
    {"state": "Tamil Nadu", "district": "Madurai", "market": "Madurai", "commodity": "Tomato", "arrival_date": "04/12/2026", "min_price": "2000", "max_price": "3000", "modal_price": "2500"},
    {"state": "Tamil Nadu", "district": "Salem", "market": "Salem", "commodity": "Tomato", "arrival_date": "04/12/2026", "min_price": "2600", "max_price": "3400", "modal_price": "3000"},
    {"state": "Karnataka", "district": "Kolar", "market": "Kolar", "commodity": "Tomato", "arrival_date": "04/12/2026", "min_price": "1000", "max_price": "1500", "modal_price": "1200"},
    {"state": "Kerala", "district": "Kollam", "market": "Kollam", "commodity": "Fish", "arrival_date": "04/12/2026", "min_price": "14000", "max_price": "18000", "modal_price": "16000"},
]


def test_market_price_nearest_level_first():
    from app.services import market
    d = market.price(["Tomato"], "Tamil Nadu", "Madurai", rows=ROWS)
    assert d["level"] == "district" and d["modal_inr_per_quintal"] == 2500 and d["per_kg_inr"] == 25
    s = market.price(["tomato"], "Tamil Nadu", "Dindigul", rows=ROWS)
    assert s["level"] == "state" and s["modal_inr_per_quintal"] == 2750 and s["markets"] == 2
    assert market.price(["Fish"], "Tamil Nadu", None, rows=ROWS)["level"] == "india"
    assert market.price(["Onion"], "Tamil Nadu", None, rows=ROWS) is None and market.price([], "Tamil Nadu", None, rows=ROWS) is None


def test_season_from_state_and_month():
    from datetime import date
    from app.services import season
    assert season.current("Tamil Nadu", date(2026, 6, 15))["season"] == "kuruvai"
    assert season.current("Tamil Nadu", date(2026, 8, 20))["season"] == "samba"
    assert season.current("Tamil Nadu", date(2026, 12, 4))["season"] == "navarai"
    assert season.current("Punjab", date(2026, 7, 1))["season"] == "kharif"
    assert season.current("Punjab", date(2026, 12, 1))["season"] == "rabi"


def test_crop_profit_uses_price_and_budget():
    info = knowledge.crop("tomato")
    no_price = plan.profit(info, 2, 80_000, None)
    lo, hi = info["yield_kg_per_acre"]
    assert no_price["yield_kg"] == [lo * 2, hi * 2] and no_price["profit_inr"] is None
    p = plan.profit(info, 2, 80_000, {"modal_inr_per_quintal": 2500}, "tomato")
    # tomato: farmer gets 33% of the market price (RBI) and 8.2% of the harvest is lost (NABCONS)
    per_kg, kept = 25 * 0.33, 1 - 0.082
    assert p["income_inr"] == [round(lo * 2 * kept * per_kg), round(hi * 2 * kept * per_kg)]
    assert p["profit_inr"][0] == p["income_inr"][0] - 80_000 and p["farmer_price_per_kg"] == 8.25 and p["farmer_share_pct"] == 33
    rice = plan.profit(knowledge.crop("rice"), 1, 30_000, {"modal_inr_per_quintal": 2250}, "rice")
    assert rice["farmer_price_per_kg"] == round(22.5 * 0.95, 2) and rice["loss_pct"] == 4.9
    assert plan.profit({"yield_kg_per_acre": None}, 1, 1, None) is None


def test_livestock_economics_defaults_and_overrides():
    from app.services import livestock
    cow = livestock.economics({"cattle_type": "cow", "count": 2})
    assert cow["product"] == "milk" and cow["output_per_month"] == 480 and cow["income_month_inr"] == 480 * 38
    assert cow["cost_month_inr"] == 9000 and cow["profit_month_inr"] == 480 * 38 - 9000 and cow["uses_defaults"]
    mine = livestock.economics({"cattle_type": "cow", "count": 2, "output_qty": 10, "output_period": "day", "sale_price_inr": 40, "cost_month_inr": 4000})
    assert mine["income_month_inr"] == 24_000 and mine["profit_month_inr"] == 16_000 and not mine["uses_defaults"]
    hen = livestock.economics({"cattle_type": "hen", "count": 50, "product": "eggs"})
    assert hen["output_per_month"] == 1200 and hen["unit"] == "egg"
    fish = livestock.economics({"cattle_type": "fish", "count": 1000}, {"per_kg_inr": 160.0})
    assert fish["price_source"] == "mandi" and fish["output_per_month"] == round(700 / 12, 1)
    assert livestock.economics({"cattle_type": "fish", "count": 1000})["price_source"] == "estimate"


def test_manure_plan_and_sustainability():
    from app.services import livestock
    m = livestock.manure_plan([{"cattle_type": "cow", "count": 3}], 2, "en")
    # 30 kg/day fresh -> 5.5 t compost a year -> about 1.1 acres at 5 t/acre
    assert m["fresh_manure_kg_day"] == 30 and m["compost_tonnes_year"] == 5.5 and m["acres_covered"] == 1.1
    assert m["biogas"]["possible"] and m["biogas"]["gas_m3_day"] == 1.2 and m["fertiliser_value_inr_year"] > 0
    assert 0 < m["sustainability"]["score"] <= 100 and m["coverage_pct"] == 55
    small = livestock.manure_plan([{"cattle_type": "hen", "count": 10}], 5, "ta")
    assert not small["biogas"]["possible"] and small["sustainability"]["score"] < m["sustainability"]["score"]
    s = livestock.summary([{"cattle_type": "cow", "count": 1}, {"cattle_type": "goat", "count": 4}], 1, "en")
    assert s["profit_month_inr"] == s["income_month_inr"] - s["cost_month_inr"] and s["manure"]["sustainability"]["parts"]["diversity"] == 7


def test_assistant_attachment_blocks():
    from app.ai.assistant import service
    b = service.attachment_blocks([{"name": "a.png", "media_type": "image/png", "data": b"PNG1"},
                                   {"name": "r.pdf", "media_type": "application/pdf", "data": b"%PDF-1.4"},
                                   {"name": "n.csv", "media_type": "text/csv", "data": "நெல்,2".encode()}])
    assert [x["type"] for x in b] == ["image", "document", "document"]
    assert b[0]["source"] == {"type": "base64", "media_type": "image/png", "data": "UE5HMQ=="}
    assert b[1]["source"]["media_type"] == "application/pdf" and b[2]["source"] == {"type": "text", "media_type": "text/plain", "data": "நெல்,2"}


def test_market_fetch_is_background_with_backoff(monkeypatch, tmp_path):
    import httpx
    from app.core.config import get_settings
    from app.services import market
    monkeypatch.setattr(get_settings(), "data_gov_in_api_key", "test-key")
    monkeypatch.setattr(market, "SNAPSHOT", tmp_path / "mandi_prices_latest.json")  # never touch the real saved file
    calls = []

    def down(key):
        calls.append(key)
        raise httpx.ReadTimeout("slow")

    market.clear_cache()
    monkeypatch.setattr(market, "_fetch_all", down)
    assert market.records(wait=2) is None and market.records(wait=2) is None
    assert len(calls) == 1  # no retry storm while data.gov.in is down
    market.clear_cache()
    monkeypatch.setattr(market, "_fetch_all", lambda key: ROWS)
    assert market.records(wait=2) == ROWS and market.SNAPSHOT.exists()  # good download saved to the file
    # data.gov.in down later: the saved day is served, marked as such
    market.clear_cache()
    monkeypatch.setattr(market, "_fetch_all", down)
    assert market.records(wait=2) == ROWS and market.status()["from_saved_file"]
    market.clear_cache()


def test_market_download_sends_app_user_agent(monkeypatch):
    """data.gov.in stalls the default python-httpx User-Agent; the download must name the app."""
    import httpx
    from app.services import market
    seen = []

    def handler(request):
        seen.append(request.headers["user-agent"])
        if len(seen) == 1:  # first try cut off mid-page, as data.gov.in sometimes does: retried
            raise httpx.RemoteProtocolError("peer closed connection", request=request)
        return httpx.Response(200, json={"total": 1, "records": ROWS[:1]})

    real = httpx.Client

    class MockClient(real):
        def __init__(self, **kw):
            super().__init__(transport=httpx.MockTransport(handler), **kw)

    monkeypatch.setattr(market.httpx, "Client", MockClient)
    monkeypatch.setattr(market.time, "sleep", lambda s: None)
    assert market._fetch_all("k") == ROWS[:1] and len(seen) == 2 and "python-httpx" not in seen[0]


def test_offline_document_passages_pick_matching_text():
    from app.ai.assistant import service
    files = [{"name": "loan.txt", "text": "Kisan Credit Card limit is 3 lakh. Interest is 7 percent.\n\nRepay within 12 months after harvest."},
             {"name": "photo.jpg", "text": None}]
    got = service.document_passages("What is the interest on my loan card?", files)
    assert got and got[0]["document"] == "loan.txt" and "7 percent" in got[0]["text"]
    assert service.document_passages("weather tomorrow", files) == []
    assert service.extract_text("a.txt", "text/plain", "நெல் 2".encode()) == "நெல் 2"
    assert service.extract_text("a.png", "image/png", b"x") is None


def test_local_ai_documents_text_passages_and_photos():
    from app.ai.assistant import service
    photo = {"name": "leaf.jpg", "media_type": "image/jpeg", "data": b"x", "text": None}
    scan = {"name": "scan.pdf", "media_type": "application/pdf", "data": b"%PDF", "text": None}
    short = {"name": "card.txt", "media_type": "text/plain", "data": b"", "text": "pH 8.4 alkaline."}
    docs, images = service.local_documents("soil pH?", [short, photo, scan], vision=False)
    assert "pH 8.4" in docs and images == [] and "leaf.jpg" in docs and "scan.pdf" in docs
    docs, images = service.local_documents("soil pH?", [short, photo], vision=True)
    assert len(images) == 1 and "leaf.jpg" not in docs
    long = {"name": "book.txt", "media_type": "text/plain", "data": b"",
            "text": "Paddy needs standing water. " * 600 + "Soil pH should be 6 to 7."}
    docs, _ = service.local_documents("What soil pH is best?", [long], vision=False)
    assert "passage" in docs and "pH should be 6 to 7" in docs and len(docs) < 8000


def test_tamil_nadu_location_verification():
    from app.utils.geo import is_in_tamil_nadu
    # Inside Tamil Nadu
    assert is_in_tamil_nadu(9.925, 78.120) is True      # Madurai
    assert is_in_tamil_nadu(13.0827, 80.2707) is True   # Chennai
    assert is_in_tamil_nadu(11.0168, 76.9558) is True   # Coimbatore
    assert is_in_tamil_nadu(12.7409, 77.8253) is True   # Hosur
    assert is_in_tamil_nadu(8.0883, 77.5385) is True    # Kanyakumari
    assert is_in_tamil_nadu(9.2876, 79.3129) is True    # Rameswaram
    assert is_in_tamil_nadu(district="Madurai") is True
    assert is_in_tamil_nadu(state="Tamil Nadu", lat=9.925, lon=78.120) is True
    # Outside Tamil Nadu
    assert is_in_tamil_nadu(12.9716, 77.5946) is False  # Bengaluru
    assert is_in_tamil_nadu(9.9312, 76.2673) is False   # Kochi
    assert is_in_tamil_nadu(8.5241, 76.9366) is False   # Trivandrum
    assert is_in_tamil_nadu(13.6288, 79.4192) is False  # Tirupati
    assert is_in_tamil_nadu(state="Karnataka") is False
    assert is_in_tamil_nadu(district="Ernakulam") is False
    assert is_in_tamil_nadu() is None


def test_strong_password_rules():
    from app.core.security import validate_strong_password
    assert validate_strong_password("AgriMate@123") == "AgriMate@123"
    for bad in ("Short@1", "lowercase@1", "UPPERCASE@1", "NoDigits@abc", "NoSpecial123"):
        with pytest.raises(ValueError):
            validate_strong_password(bad)
