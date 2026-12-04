"""Transport cost comparison from documented per-km assumptions.

No live provider is integrated. To add one later, implement `quote(request) -> list[dict]`
returning the same option shape and append it to PROVIDERS; estimates stay as the fallback.
"""
import math

from app.services import knowledge
from app.utils.geo import haversine_km

PROVIDERS: list = []  # future live transport-provider integrations


def estimate(inp: dict, lang: str = "en") -> dict:
    kb = knowledge.load("transport")
    straight = haversine_km(inp["origin_lat"], inp["origin_lon"], inp["dest_lat"], inp["dest_lon"])
    dist = round(straight * kb["_meta"]["road_factor"], 1)
    qty = inp["quantity_kg"]
    budget = inp.get("budget_inr")
    options = []
    for v in kb["vehicles"]:
        if v.get("shared"):
            share = min(1.0, qty / v["payload_kg"])
            one_way = [round(max(v["min_charge"], r * dist) * share) for r in v["rate_per_km"]]
            trips = 1
        else:
            trips = math.ceil(qty / v["payload_kg"])
            one_way = [round(max(v["min_charge"], r * dist) * trips) for r in v["rate_per_km"]]
        round_trip = [c * 2 for c in one_way]
        load_pct = round(100 * qty / (v["payload_kg"] * trips)) if not v.get("shared") else None
        options.append({
            "key": v["key"], "name": knowledge.pick(v, "name", lang), "trips": trips, "load_pct": load_pct,
            "cost_one_way_inr": one_way, "cost_with_empty_return_inr": round_trip,
            "within_budget": (round_trip[1] <= budget) if budget else None,
            "note": knowledge.pick(v, "note", lang),
            "suitable": not (v["key"] == "tractor_trailer" and dist > 40),
        })
    usable = [o for o in options if o["suitable"]]
    cheapest = min(usable, key=lambda o: o["cost_with_empty_return_inr"][0]) if usable else None
    return {
        "label": kb["_meta"]["basis"], "distance_km": dist, "distance_note": kb["_meta"]["road_factor_note"],
        "options": options, "suggested": cheapest["key"] if cheapest else None,
        "live_providers": len(PROVIDERS), "handling": kb[f"handling_{lang}"],
    }
