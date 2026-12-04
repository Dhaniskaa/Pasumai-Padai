"""Grain storage risk and recommendation. Transparent points-based rules; every point is listed."""
import math
from datetime import date, timedelta

from app.services import knowledge


def analyze(inp: dict, weather: dict | None, lang: str = "en") -> dict:
    T = lambda en, ta: ta if lang == "ta" else en  # noqa: E731
    kb = knowledge.load("storage")
    grain = kb["grains"].get(inp["grain"])
    if grain is None:
        raise ValueError(f"Unknown grain '{inp['grain']}'. Options: {', '.join(kb['grains'])}")
    have = set(inp.get("existing_facilities") or [])
    space = inp.get("storage_space") or "indoor_room"  # indoor_room / open_yard / none
    points, factors, warnings = 0, [], []

    m = inp.get("moisture_pct")
    safe = grain["safe_moisture_pct"]
    if m is None:
        points += 1
        factors.append(T("Grain moisture not measured (+1)", "தானிய ஈரப்பதம் அளக்கப்படவில்லை (+1)"))
        warnings.append(T(f"Measure moisture before storing. Safe level for {grain['name_en']} is {safe}% or below.",
                          f"சேமிக்கும் முன் ஈரப்பதம் அளக்கவும். {grain['name_ta']}க்கு பாதுகாப்பான அளவு {safe}% அல்லது குறைவு."))
    elif m > safe + 2:
        points += 3
        factors.append(T(f"Moisture {m}% is well above safe {safe}% (+3)", f"ஈரப்பதம் {m}%, பாதுகாப்பான {safe}%-ஐ விட மிக அதிகம் (+3)"))
        warnings.append(T("Dry the grain further before bagging. Wet grain heats up and grows mould.",
                          "மூட்டை கட்டும் முன் மேலும் உலர்த்தவும். ஈரமான தானியம் சூடாகி பூஞ்சை பிடிக்கும்."))
    elif m > safe:
        points += 2
        factors.append(T(f"Moisture {m}% is above safe {safe}% (+2)", f"ஈரப்பதம் {m}%, பாதுகாப்பான {safe}%-ஐ விட அதிகம் (+2)"))
        warnings.append(T("Dry 1–2 more sunny days before storing.", "சேமிக்கும் முன் இன்னும் 1–2 வெயில் நாட்கள் உலர்த்தவும்."))

    rain_days = []
    if weather:
        nxt = weather["daily"][:3]
        max_prob = max((d["rain_prob"] or 0) for d in nxt)
        hum = max((d["humidity_mean"] or 0) for d in nxt)
        rain_days = [d["date"] for d in nxt if (d["rain_prob"] or 0) >= 60]
        if max_prob >= 70:
            points += 3
            factors.append(T(f"Rain probability up to {max_prob}% in 3 days (+3)", f"3 நாட்களில் மழை வாய்ப்பு {max_prob}% வரை (+3)"))
        elif max_prob >= 40:
            points += 2
            factors.append(T(f"Rain probability up to {max_prob}% in 3 days (+2)", f"3 நாட்களில் மழை வாய்ப்பு {max_prob}% வரை (+2)"))
        if space == "open_yard" and max_prob >= 40:
            points += 1
            factors.append(T("Stored in an open yard with rain likely (+1)", "மழை வாய்ப்புடன் திறந்த வெளியில் சேமிப்பு (+1)"))
        if hum >= 80:
            points += 2
            factors.append(T(f"Mean humidity up to {hum}% (+2)", f"சராசரி ஈரப்பதம் {hum}% வரை (+2)"))
        elif hum >= 70:
            points += 1
            factors.append(T(f"Mean humidity up to {hum}% (+1)", f"சராசரி ஈரப்பதம் {hum}% வரை (+1)"))
        if rain_days:
            warnings.append(T(f"Rain likely on {', '.join(rain_days)}: keep stacks covered, tied and off the ground.",
                              f"{', '.join(rain_days)} அன்று மழை வாய்ப்பு: மூட்டைகளை மூடி, கட்டி, தரையிலிருந்து உயர்த்தி வைக்கவும்."))
    else:
        factors.append(T("Weather unavailable: rain risk not scored", "வானிலை கிடைக்கவில்லை: மழை ஆபத்து கணக்கிடப்படவில்லை"))
    if "platform" not in have:
        points += 1
        factors.append(T("No raised platform (+1)", "உயர்த்திய மேடை இல்லை (+1)"))

    level = "high" if points >= 6 else "medium" if points >= 3 else "low"
    qty = inp["quantity_kg"]
    bags = math.ceil(qty / 50)
    budget = inp.get("budget_inr")
    options = []
    for meth in kb["methods"]:
        if meth["key"] == "raised_platform" and "platform" in have:
            continue
        if meth["key"] == "tarpaulin" and "tarpaulin" in have:
            continue
        if meth["key"] == "hermetic_bags" and "hermetic" in have:
            continue
        cost = meth["cost_inr"]
        est = [c * bags for c in cost] if cost and meth["per"] == "bag_50kg" else cost
        need = (("rain" in meth["fits"] and (rain_days or space == "open_yard")) or
                ("humidity" in meth["fits"] and points >= 3) or "any" in meth["fits"] or
                ("large" in meth["fits"] and qty >= 5000))
        options.append({
            "key": meth["key"], "name": knowledge.pick(meth, "name", lang), "why": knowledge.pick(meth, "why", lang),
            "estimated_cost_inr": est, "cost_basis": "per 50 kg bag x bags" if meth["per"] == "bag_50kg" else meth["per"],
            "within_budget": (est[1] <= budget) if (est and budget) else None, "priority": "suggested" if need else "optional",
            "source": meth.get("source"),
        })
    options.sort(key=lambda o: (o["priority"] != "suggested", (o["estimated_cost_inr"] or [10**9])[0]))

    start = date.fromisoformat(inp["harvest_date"]) if inp.get("harvest_date") else date.today()
    start = max(start, date.today())
    reminders = [{"date": (start + timedelta(days=7 * i)).isoformat(),
                  "text": T("Check stacks for heat, smell, insects and damp", "மூட்டைகளில் சூடு, நாற்றம், பூச்சி, ஈரம் பார்க்கவும்")}
                 for i in range(1, 5)]
    return {
        "risk_level": level, "risk_points": points, "factors": factors, "warnings": warnings,
        "safe_moisture_pct": safe, "moisture_source": "farmer_reading" if m is not None else "not_measured",
        "bags_50kg": bags, "options": options, "checklist": kb[f"checklist_{lang}"],
        "reminders": reminders, "disclaimer": kb["_meta"][f"disclaimer_{lang}"],
        "cost_note": kb["_meta"]["cost_basis"],
        "weather_source": weather["source"] if weather else None,
    }
