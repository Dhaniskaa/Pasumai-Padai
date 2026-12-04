"""Livestock economics and the manure-to-soil plan.

Defaults come from knowledge/livestock.json (developer estimates, labelled as such); every value the
farmer enters (count, output per animal, sale price, monthly cost) overrides them. Fish uses today's
data.gov.in mandi price near the farmer when no price is entered.
"""
from app.services import knowledge

PER_MONTH = {"day": 30, "month": 1, "year": 1 / 12}
N_NEED_KG_PER_ACRE_YEAR = 100  # about 50 kg N per acre per season, two seasons a year
BIOGAS_MIN_DUNG_KG_DAY = 25    # smallest family plant (1 m3/day) needs about 25 kg fresh dung a day
RUMINANTS = {"cow", "buffalo", "goat", "sheep", "bullock"}


def kb() -> dict:
    return knowledge.load("livestock")


def kind(key: str) -> dict:
    return kb()["kinds"].get(key) or kb()["kinds"]["other"]


def product_default(key: str, product: str | None) -> dict | None:
    prods = kind(key)["products"]
    return next((p for p in prods if p["key"] == product), prods[0] if prods else None)


def types(lang: str) -> list[dict]:
    out = []
    for key, k in kb()["kinds"].items():
        out.append({"key": key, "name": knowledge.pick(k, "name", lang), "group": k["group"],
                    "products": k["products"], "cost_per_animal_month_inr": k["cost_per_animal_month_inr"],
                    "manure_kg_day": k["manure_kg_day"], "count_hint": knowledge.pick(k, "count_hint", lang) if k.get("count_hint_en") else None,
                    "byproduct": knowledge.pick(k, "byproduct", lang)})
    return out


def economics(g: dict, fish_price: dict | None = None) -> dict:
    """Monthly output, income, cost and profit for one group of animals. `g` is the stored record as a dict."""
    k = kind(g["cattle_type"])
    d = product_default(g["cattle_type"], g.get("product"))
    count = g.get("count") or 0
    product = g.get("product") or (d["key"] if d else None)
    qty = g.get("output_qty") if g.get("output_qty") is not None else (d["per_animal"] if d else 0)
    period = g.get("output_period") or (d["period"] if d else "month")
    price, price_src = g.get("sale_price_inr"), "you"
    if price is None:
        if d and d.get("mandi_commodities") and fish_price:
            price, price_src = fish_price["per_kg_inr"], "mandi"
        else:
            price, price_src = (d["price_inr"] if d else 0), "estimate"
    cost = g.get("cost_month_inr") if g.get("cost_month_inr") is not None else k["cost_per_animal_month_inr"]
    out_month = qty * count * PER_MONTH.get(period, 1)
    income = out_month * price
    spend = cost * count
    return {"product": product, "unit": d["unit"] if d else None, "output_per_animal": qty, "period": period,
            "output_per_month": round(out_month, 1), "price_inr": price, "price_source": price_src,
            "mandi": fish_price if price_src == "mandi" else None,
            "cost_per_animal_month_inr": cost, "income_month_inr": round(income), "cost_month_inr": round(spend),
            "profit_month_inr": round(income - spend), "profit_year_inr": round((income - spend) * 12),
            "uses_defaults": any(g.get(f) is None for f in ("output_qty", "sale_price_inr", "cost_month_inr"))}


def _score_level(s: int) -> str:
    return "high" if s >= 70 else "medium" if s >= 40 else "low"


def manure_plan(groups: list[dict], area_acres: float | None, lang: str) -> dict:
    """What the animals' waste is worth to the soil, how much land it covers, biogas, and a 0-100 sustainability score."""
    meta = kb()["_meta"]
    area = area_acres or 1.0
    fresh_day = n = p = k_ = 0.0
    biogas_dung = 0.0
    kinds, tips = set(), []
    for g in groups:
        k = kind(g["cattle_type"])
        kinds.add(g["cattle_type"])
        dung = k["manure_kg_day"] * (g.get("count") or 0)
        fresh_day += dung
        compost_kg_year = dung * 365 * meta["compost_fraction"]
        n += compost_kg_year * k["manure_npk_pct"][0] / 100
        p += compost_kg_year * k["manure_npk_pct"][1] / 100
        k_ += compost_kg_year * k["manure_npk_pct"][2] / 100
        if k["biogas"]:
            biogas_dung += dung
        tip = knowledge.pick(k, "byproduct", lang)
        if tip not in tips:
            tips.append(tip)
    compost_t = fresh_day * 365 * meta["compost_fraction"] / 1000
    acres = compost_t / meta["manure_tonnes_per_acre"]
    v = meta["nutrient_value_inr_per_kg"]
    value = n * v["n"] + p * v["p2o5"] + k_ * v["k2o"]
    m3 = biogas_dung * meta["biogas_m3_per_kg_dung"]
    lpg_kg_month = m3 * 30 * meta["lpg_kg_per_m3_biogas"]
    biogas_ok = biogas_dung >= BIOGAS_MIN_DUNG_KG_DAY

    coverage = min(acres / area, 1.0)
    n_share = min(n / (area * N_NEED_KG_PER_ACRE_YEAR), 1.0)
    parts = {
        "manure_coverage": round(40 * coverage),
        "fertiliser_replaced": round(30 * n_share),
        "biogas": 10 if biogas_ok else round(10 * min(biogas_dung / BIOGAS_MIN_DUNG_KG_DAY, 1.0) * 0.5),
        "diversity": {0: 0, 1: 4, 2: 7}.get(len(kinds), 10),
        "residue_loop": 10 if kinds & RUMINANTS else 5 if kinds else 0,
    }
    score = sum(parts.values())
    en = lang == "en"
    advice = []
    if fresh_day:
        advice.append(("Compost the manure for 2 to 3 months (pit or heap, kept moist and shaded) before spreading; fresh manure can burn roots and spread weeds."
                       if en else "எருவை 2-3 மாதங்கள் குழியில் / குவியலில் ஈரமாக, நிழலில் மக்க வைத்து பின் இடவும்; புதிய எரு வேர்களைக் கருக்கும், களை பரப்பும்."))
        advice.append(("Mixing 1 part manure with earthworms (vermicompost) doubles its value and is ready in about 60 days."
                       if en else "மண்புழு சேர்த்து மண்புழு உரமாக்கினால் மதிப்பு இரட்டிப்பாகும், சுமார் 60 நாட்களில் தயார்."))
    if coverage < 1 and fresh_day:
        advice.append((f"Your manure covers about {acres:.1f} of {area:g} acres at {meta['manure_tonnes_per_acre']} t/acre: use it first on vegetables and the most tired field."
                       if en else f"உங்கள் எரு {area:g} ஏக்கரில் சுமார் {acres:.1f} ஏக்கருக்கு ({meta['manure_tonnes_per_acre']} டன்/ஏக்கர்) போதும்: முதலில் காய்கறி, சத்து குறைந்த வயலுக்கு இடவும்."))
    if biogas_ok:
        advice.append((f"You have enough dung for a {max(1, round(m3))} m3 biogas plant (cooking gas + slurry that is still good manure). Ask the agriculture office about the biogas subsidy."
                       if en else f"{max(1, round(m3))} m³ சாண எரிவாயு கலனுக்கு போதுமான சாணம் உள்ளது (சமையல் எரிவாயு + நல்ல உரமாகும் கழிவுக் குழம்பு). மானியத்துக்கு வேளாண் அலுவலகத்தை அணுகவும்."))
    advice.append(("Well-composted manure usually lifts crop yields by about 5 to 10% and keeps the soil soft, holding more water every year you use it; get a soil test to cut chemical fertiliser by the same amount."
                   if en else "நன்கு மக்கிய எரு பொதுவாக மகசூலை 5-10% உயர்த்தும், ஒவ்வொரு ஆண்டும் மண்ணை மென்மையாக்கி நீரைத் தக்கவைக்கும்; மண் பரிசோதனை செய்து அதே அளவு ரசாயன உரத்தைக் குறைக்கவும்."))
    return {
        "fresh_manure_kg_day": round(fresh_day, 1), "compost_tonnes_year": round(compost_t, 1),
        "nutrients_kg_year": {"n": round(n), "p2o5": round(p), "k2o": round(k_)},
        "fertiliser_value_inr_year": round(value), "acres_covered": round(acres, 1), "farm_acres": area,
        "coverage_pct": round(coverage * 100),
        "biogas": {"possible": biogas_ok, "dung_kg_day": round(biogas_dung, 1), "gas_m3_day": round(m3, 2),
                   "lpg_kg_month": round(lpg_kg_month, 1), "saving_inr_month": round(lpg_kg_month * meta["lpg_inr_per_kg"])},
        "sustainability": {"score": score, "level": _score_level(score), "parts": parts},
        "yield_benefit_pct": [5, 10],
        "tips": tips, "advice": advice,
        "note": ("Estimates from typical manure and nutrient values; not measured on your farm. A soil test shows the real change."
                 if en else "வழக்கமான எரு, சத்து மதிப்புகளிலிருந்து மதிப்பீடு; உங்கள் பண்ணையில் அளக்கப்படவில்லை. மண் பரிசோதனை உண்மை மாற்றத்தைக் காட்டும்."),
    }


def summary(groups: list[dict], area_acres: float | None, lang: str, fish_price: dict | None = None) -> dict:
    econ = [economics(g, fish_price) for g in groups]
    inc = sum(e["income_month_inr"] for e in econ)
    cost = sum(e["cost_month_inr"] for e in econ)
    return {"income_month_inr": inc, "cost_month_inr": cost, "profit_month_inr": inc - cost, "profit_year_inr": (inc - cost) * 12,
            "manure": manure_plan(groups, area_acres, lang) if groups else None}
