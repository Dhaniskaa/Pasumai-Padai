"""Rule-based irrigation estimate using FAO-56 crop coefficients and Open-Meteo reference ET (ET0).

Formula (shown to the farmer):
  ETc = Kc(stage) x ET0                          crop water use, mm/day
  effective rain = 0.8 x forecast rain           only on days with rain probability >= 50%
  net need (3 days) = max(0, sum ETc - sum effective rain)
  gross need = net need / method efficiency      flood 0.60, furrow 0.65, sprinkler 0.75, drip 0.90
  litres per acre = mm x 4046.86
No field sensor is connected: every number is an estimate.
"""
from datetime import date, timedelta

from app.services import knowledge

EFFICIENCY = {"flood": 0.60, "furrow": 0.65, "sprinkler": 0.75, "drip": 0.90}
# Rule-of-thumb days a soil holds usable water at typical root depth.
SOIL_INTERVAL_DAYS = {"sandy": 3, "red": 5, "laterite": 5, "alluvial": 6, "clay_loam": 7, "black": 8}
M2_PER_ACRE = 4046.86


def stage_kc(kc: dict, stage: str) -> float:
    return {"initial": kc["ini"], "development": (kc["ini"] + kc["mid"]) / 2, "mid": kc["mid"], "late": kc["end"]}[stage]


def stage_from_days(days: int, duration: int) -> str:
    f = days / max(duration, 1)
    return "initial" if f < 0.15 else "development" if f < 0.40 else "mid" if f < 0.80 else "late"


def advise(inp: dict, weather: dict, lang: str = "en") -> dict:
    T = lambda en, ta: ta if lang == "ta" else en  # noqa: E731
    info = knowledge.crop(inp["crop"])
    if info is None:
        raise ValueError(f"Unknown crop '{inp['crop']}'")
    duration = sum(info["duration_days"]) // 2
    stage = inp.get("stage") or stage_from_days(inp.get("days_after_sowing") or 0, duration)
    method = inp.get("irrigation_method") or "flood"
    eff = EFFICIENCY.get(method, 0.6)
    days = weather["daily"][:3]
    steps, tips = [], []

    if info.get("kc"):
        kc = stage_kc(info["kc"], stage)
        etc = sum(kc * (d["et0_mm"] or 0) for d in days)
        steps.append(f"Kc ({stage}) = {kc:.2f} (FAO-56)")
        steps.append(f"ET0 next 3 days = {sum((d['et0_mm'] or 0) for d in days):.1f} mm (Open-Meteo)")
        steps.append(f"ETc = {etc:.1f} mm")
    else:
        kc, etc = None, None
        steps.append("No FAO-56 Kc in the knowledge base for this crop; showing rain and soil guidance only.")

    eff_rain = sum(0.8 * (d["rain_mm"] or 0) for d in days if (d["rain_prob"] or 0) >= 50)
    steps.append(f"Effective rain = {eff_rain:.1f} mm")
    net = max(0.0, etc - eff_rain) if etc is not None else None
    gross = net / eff if net is not None else None
    if gross is not None:
        steps.append(f"Net need = {net:.1f} mm, gross with {method} ({eff:.0%}) = {gross:.1f} mm")

    obs = inp.get("soil_moisture")  # farmer hand-squeeze observation: dry / moist / wet (no sensor support yet)
    rain_soon = any((d["rain_prob"] or 0) >= 70 and (d["rain_mm"] or 0) >= 10 for d in days[:2])
    if obs == "wet":
        decision = "skip_wet"
    elif rain_soon and obs == "dry":
        decision = "irrigate_light"
    elif rain_soon:
        decision = "skip_rain"
    elif obs == "dry" or (net is not None and net >= 10):
        decision = "irrigate_now"
    else:
        decision = "irrigate_soon"

    messages = {
        "skip_wet": T("Soil is wet. Do not irrigate today.", "மண் ஈரமாக உள்ளது. இன்று நீர் பாய்ச்ச வேண்டாம்."),
        "skip_rain": T("Good rain is likely in the next 2 days. Hold irrigation and check again after the rain.",
                       "அடுத்த 2 நாட்களில் நல்ல மழை வாய்ப்பு. நீர் பாய்ச்சுவதை நிறுத்தி மழைக்குப் பின் பார்க்கவும்."),
        "irrigate_light": T("Soil is dry, but good rain is likely within 2 days. Give only a light irrigation now, and only if plants are wilting.",
                            "மண் வறண்டுள்ளது, ஆனால் 2 நாட்களில் நல்ல மழை வாய்ப்பு. செடிகள் வாடினால் மட்டும் இப்போது லேசாக நீர் பாய்ச்சவும்."),
        "irrigate_now": T("Irrigate now, preferably early morning or evening.", "இப்போது நீர் பாய்ச்சவும், காலை அல்லது மாலையில்."),
        "irrigate_soon": T("No urgent need. Check soil moisture again on the date below.", "அவசரம் இல்லை. கீழே உள்ள தேதியில் மண் ஈரத்தை மீண்டும் பார்க்கவும்."),
    }

    if inp["crop"] == "rice":
        tips.append(T("Paddy: try alternate wetting and drying (AWD). Let standing water drop below the surface before re-flooding to save water (IRRI).",
                      "நெல்: மாற்று நனைத்தல்-உலர்த்தல் (AWD) முறையில் நீரைச் சேமிக்கலாம்."))
    if method in ("flood", "furrow"):
        tips.append(T("Drip irrigation could cut water use for this crop; see Government schemes for micro-irrigation subsidy.",
                      "சொட்டு நீர் பாசனம் நீரைச் சேமிக்கும்; நுண்ணீர் பாசன மானியத்தை அரசு திட்டங்களில் பார்க்கவும்."))
    if inp.get("groundwater") in ("poor", "none"):
        tips.append(T("Groundwater is low: mulch the soil and irrigate at critical stages (flowering, grain filling) first.",
                      "நிலத்தடி நீர் குறைவு: மூடாக்கு இட்டு, பூக்கும் பருவத்திற்கு முன்னுரிமை கொடுக்கவும்."))

    interval = SOIL_INTERVAL_DAYS.get(inp.get("soil_type") or "", 5)
    next_check = date.today() + timedelta(days=1 if decision == "irrigate_now" else min(interval, 3) if decision != "skip_rain" else 2)
    area = inp.get("area_acres") or 1.0
    return {
        "label": T("Estimate from weather forecast and FAO-56 rules. No soil sensor is connected.",
                   "வானிலை முன்னறிவிப்பு, FAO-56 விதிகள் அடிப்படையிலான மதிப்பீடு. மண் சென்சார் இணைக்கப்படவில்லை."),
        "stage": stage,
        "decision": decision,
        "message": messages[decision],
        "water_need_mm_3days": round(gross, 1) if gross is not None else None,
        "litres_per_acre_3days": round(gross * M2_PER_ACRE) if gross is not None else None,
        "litres_total_3days": round(gross * M2_PER_ACRE * area) if gross is not None else None,
        "soil_moisture_source": "farmer_observation" if obs else "not_provided",
        "next_assessment": next_check.isoformat(),
        "calculation": steps,
        "tips": tips,
        "weather_source": weather["source"],
    }
