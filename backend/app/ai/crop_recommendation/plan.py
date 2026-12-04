"""Per-crop action plan shown with each suggested crop: growing steps, schemes that fit, and a loan plan.

Everything comes from the shipped knowledge files (schedule_template.json, schemes.json, loans.json);
no amount, rate or rule is invented here, only arithmetic on those values and the calculated budget.
"""
import math

from app.services import knowledge

MAX_SCHEMES = 5
# Sold fresh at Uzhavar Sandhai; everything else (grains, pulses, cotton, oilseeds) goes to e-NAM.
FRESH_PRODUCE = {"tomato", "watermelon", "muskmelon", "banana", "mango", "grapes", "papaya", "orange", "pomegranate", "coconut", "apple"}


def _duration(info: dict) -> int:
    return min(sum(info["duration_days"]) // 2, 365)


def steps(info: dict, lang: str) -> list[dict]:
    """Generic stage plan stretched to this crop's duration (day 0 = sowing)."""
    dur = _duration(info)
    out = []
    for t in knowledge.load("schedule_template")["tasks"]:
        out.append({"day": t["day"] if "day" in t else round(t["frac"] * dur), "stage": t["stage"],
                    "title": knowledge.pick(t, "title", lang), "detail": knowledge.pick(t, "detail", lang)})
    return out


def _why(key: str, lang: str) -> str:
    return {
        "pmfby": ("Insure this crop against drought, flood and pest loss.", "வறட்சி, வெள்ளம், பூச்சி இழப்புக்கு இந்தப் பயிரைக் காப்பீடு செய்யுங்கள்."),
        "soil_health_card": ("Your N-P-K is an AI estimate; a free soil test makes the fertilizer budget exact.", "உங்கள் N-P-K AI மதிப்பீடு; இலவச மண் பரிசோதனை உர செலவைத் துல்லியமாக்கும்."),
        "pmksy_pdmc": ("Subsidy for drip or sprinkler: saves water and fertilizer on this crop.", "சொட்டு / தெளிப்பு நீர்ப்பாசன மானியம்: நீர், உரம் சேமிப்பு."),
        "smam": ("You have no tractor: subsidy on machines cuts the machinery cost.", "டிராக்டர் இல்லை: இயந்திர மானியம் செலவைக் குறைக்கும்."),
        "pm_kusum": ("Solar pump subsidy lowers the pumping cost for your well.", "சூரிய பம்ப் மானியம் கிணற்று பம்பிங் செலவைக் குறைக்கும்."),
        "uzhavar_sandhai": ("Sell this produce directly at a farmers' market, no commission.", "உழவர் சந்தையில் நேரடியாக, கமிஷன் இல்லாமல் விற்கலாம்."),
        "enam": ("Sell the harvest online to more traders for a better price.", "அதிக வியாபாரிகளுக்கு ஆன்லைனில் விற்று நல்ல விலை பெறலாம்."),
        "pm_kisan": ("₹6,000 a year income support towards input costs.", "இடுபொருள் செலவுக்கு ஆண்டுக்கு ₹6,000 உதவி."),
    }[key][0 if lang == "en" else 1]


def schemes(crop: str, info: dict, farmer: dict, npk_estimated: bool, lang: str) -> list[dict]:
    facts = {"farmer": farmer.get("is_farmer") is not False, "land": bool(farmer.get("area_acres")),
             "water": farmer.get("water_source") not in (None, "rainfed", "none")}
    water = info.get("water_mm") or [0, 0]
    fresh = crop in FRESH_PRODUCE
    wanted = ["pmfby"]
    if npk_estimated:
        wanted.append("soil_health_card")
    if farmer.get("irrigation_method") not in ("drip", "sprinkler") and (water[0] >= 500 or _duration(info) >= 270 or fresh):
        wanted.append("pmksy_pdmc")
    if farmer.get("has_tractor") is not True:
        wanted.append("smam")
    if farmer.get("water_source") in ("borewell", "open_well"):
        wanted.append("pm_kusum")
    wanted.append("uzhavar_sandhai" if fresh else "enam")
    wanted.append("pm_kisan")
    by_key = {s["key"]: s for s in knowledge.load("schemes")["schemes"]}
    out = []
    for key in wanted:
        s = by_key.get(key)
        if not s or not all(facts.get(k, False) for k, need in s.get("rules", {}).items() if need):
            continue
        out.append({"key": key, "category": s["category"], "name": knowledge.pick(s, "name", lang), "why": _why(key, lang),
                    "benefits": knowledge.pick(s, "benefits", lang), "apply": knowledge.pick(s, "apply", lang),
                    "official_source": s["official_source"]})
    return out[:MAX_SCHEMES]


def loan(info: dict, budget_inr: int | None, lang: str) -> dict | None:
    """Crop loan sized to the calculated budget, repaid one month after harvest."""
    if not budget_inr:
        return None
    amount = int(math.ceil(budget_inr / 1000) * 1000)
    months = min(math.ceil(_duration(info) / 30) + 1, 12)
    options = []
    for o in knowledge.load("loans")["options"]:
        prompt = round(amount * o["prompt_rate_pct"] / 100 * months / 12)
        late = round(amount * o["rate_pct"] / 100 * months / 12)
        cap = o["subvention_limit_inr"]
        options.append({
            "key": o["key"], "name": knowledge.pick(o, "name", lang), "apply": knowledge.pick(o, "apply", lang),
            "official_source": o["official_source"],
            "rate_pct": o["rate_pct"], "prompt_rate_pct": o["prompt_rate_pct"],
            "interest_if_prompt_inr": prompt, "interest_if_late_inr": late,
            "repay_by_month": months,
            "above_subsidised_limit": bool(cap and amount > cap),
            "collateral_may_be_needed": bool(o["collateral_free_limit_inr"] and amount > o["collateral_free_limit_inr"]),
        })
    return {"amount_inr": amount, "months": months, "options": options,
            "note": {"en": "Typical rates from the Government interest subvention scheme; not re-verified. Your bank or society confirms the final rate and limit.",
                     "ta": "அரசு வட்டி மானியத் திட்ட வழக்கமான விகிதங்கள்; மறு சரிபார்க்கப்படவில்லை. இறுதி விகிதம், வரம்பை வங்கி / சங்கம் உறுதிசெய்யும்."}[lang]}


def profit(info: dict, area_acres: float, budget_inr: int | None, price: dict | None) -> dict | None:
    """Expected yield at harvest and profit = yield x today's mandi price - calculated budget."""
    y = info.get("yield_kg_per_acre")
    if not y:
        return None
    lo, hi = y[0] * area_acres, y[1] * area_acres
    out = {"yield_kg": [round(lo), round(hi)], "yield_quintal": [round(lo / 100, 1), round(hi / 100, 1)],
           "yield_per_acre_kg": y, "area_acres": area_acres, "price": price, "income_inr": None, "profit_inr": None,
           "profit_mid_inr": None}
    if price:
        per_kg = price["modal_inr_per_quintal"] / 100
        inc = [round(lo * per_kg), round(hi * per_kg)]
        cost = budget_inr or 0
        out.update(income_inr=inc, profit_inr=[inc[0] - cost, inc[1] - cost], profit_mid_inr=round(sum(inc) / 2 - cost))
    return out


def attach(result: dict, farmer: dict, npk_estimated: bool, lang: str, price_for=None) -> dict:
    """`price_for(commodities) -> dict | None` gives today's mandi price near the farmer (None = unavailable)."""
    area = farmer.get("area_acres") or 1.0
    for group in ("recommended", "alternatives"):
        for c in result[group]:
            info = knowledge.crop(c["crop"])
            total = (c.get("budget") or {}).get("total_inr") or (c["estimated_cost_inr"][1] if c.get("estimated_cost_inr") else None)
            price = price_for(info.get("mandi_commodities") or []) if price_for else None
            c["profit"] = profit(info, area, total, price)
            if group == "recommended":
                c["plan"] = {"steps": steps(info, lang), "schemes": schemes(c["crop"], info, farmer, npk_estimated, lang), "loan": loan(info, total, lang)}
    return result
