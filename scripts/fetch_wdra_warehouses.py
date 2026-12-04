"""Download the official list of WDRA-registered warehouses for a state and locate each one.

    python scripts/fetch_wdra_warehouses.py                # Tamil Nadu
    python scripts/fetch_wdra_warehouses.py --state 33 --out datasets/facilities/wdra_tamil_nadu.csv

Source: Warehousing Development and Regulatory Authority (Government of India), public list at
https://website.wdra.gov.in/web/wdra/registered-warehouses. WDRA gives name, address, district,
capacity, contact and registration validity but no coordinates, so each warehouse is placed with
Open-Meteo geocoding: first at its village / town from the address (location_precision = "town"),
else at its district headquarters ("district"). Distances shown in the app are therefore approximate.
"""
import argparse
import csv
import difflib
import html
import re
import sys
import time
from datetime import date, datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
PAGE = "https://website.wdra.gov.in/web/wdra/registered-warehouses"
GEOCODE = "https://geocoding-api.open-meteo.com/v1/search"
COLUMNS = ["whm_name", "name", "wh_id", "address", "district", "state", "capacity_tonnes", "registered_on",
           "valid_until", "contact", "status", "remarks"]
STATE_NAMES = {"33": "Tamil Nadu"}
UA = {"User-Agent": "AgriMate-AI-data-import/1.0"}


def _cells(row_html: str) -> list[str]:
    cells = re.findall(r"<td[^>]*>(.*?)</td>", row_html, flags=re.S | re.I)
    return [" ".join(html.unescape(re.sub(r"<[^>]+>", " ", c)).split()) for c in cells]


def fetch(state: str) -> list[dict]:
    with httpx.Client(timeout=60, follow_redirects=True, headers=UA) as client:
        page = client.get(PAGE).text
        form = re.search(r'<form[^>]+action="([^"]*processWarehouseListReport[^"]*)"', page)
        if not form:
            raise SystemExit("WDRA page changed: warehouse list form not found")
        action = html.unescape(form.group(1))
        ns = re.search(r"p_p_id=([^&]+)", action).group(1)
        r = client.post(action, data={f"_{ns}_formDate": str(int(time.time() * 1000)), f"_{ns}_selectStateName": state})
        r.raise_for_status()
    body = re.search(r"<tbody[^>]*>(.*?)</tbody>", r.text, flags=re.S | re.I)
    rows = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", body.group(1) if body else "", flags=re.S | re.I):
        c = _cells(tr)
        if len(c) >= len(COLUMNS):
            rows.append(dict(zip(COLUMNS, c[:len(COLUMNS)])))
    return rows


def _iso(d: str) -> str:
    try:
        return datetime.strptime(d, "%d-%b-%Y").date().isoformat()
    except ValueError:
        return ""


_geo_cache: dict = {}


def _same(a: str | None, b: str | None) -> bool:
    """District names are spelt many ways (Thiruvallur / Tiruvallur, Kancheepuram / Kanchipuram)."""
    if not a or not b:
        return False
    norm = lambda x: re.sub(r"[^a-z]", "", x.lower()).replace("h", "").replace("ee", "i").replace("oo", "u")  # noqa: E731
    a, b = norm(a), norm(b)
    return a in b or b in a or difflib.SequenceMatcher(None, a, b).ratio() >= 0.8


def _geocode(name: str, state_name: str, district: str | None) -> tuple[float, float] | None:
    key = (name.lower(), district and district.lower())
    if key in _geo_cache:
        return _geo_cache[key]
    hit = None
    try:
        r = httpx.get(GEOCODE, params={"name": name, "count": 10, "country": "IN", "language": "en"}, headers=UA, timeout=20)
        for g in r.json().get("results") or []:
            if g.get("admin1") != state_name:
                continue
            if district and not (_same(district, g.get("admin2")) or _same(district, g.get("name"))):
                continue
            hit = (g["latitude"], g["longitude"])
            break
    except (httpx.HTTPError, ValueError):
        hit = None
    _geo_cache[key] = hit
    time.sleep(0.05)
    return hit


def _places(address: str) -> list[str]:
    """Village / town candidates from the address, last part first (WDRA addresses end with the place)."""
    out = []
    for part in reversed([p.strip() for p in re.split(r"[,.]", address) if p.strip()]):
        part = re.sub(r"\b(post|po|taluk|tk|tq|village|vill|main road|road|street|st|ltd|district|dt)\b", " ", part, flags=re.I)
        part = re.sub(r"[\d/\-()]+", " ", part)
        part = " ".join(w for w in part.split() if len(w) > 2)
        if part and part.lower() not in (p.lower() for p in out):
            out.append(part)
    return out[:3]


def locate(rows: list[dict], state_name: str) -> None:
    for i, r in enumerate(rows, 1):
        district = r["district"] or None
        where, precision = None, None
        for place in _places(r["address"]):
            where = _geocode(place, state_name, district)
            if where:
                precision = "town"
                break
        if not where and district:
            where = _geocode(district, state_name, None)
            precision = "district" if where else None
        r["latitude"], r["longitude"] = (where if where else ("", ""))
        r["location_precision"] = precision or ""
        if i % 50 == 0:
            print(f"  located {i}/{len(rows)}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", default="33", help="WDRA state code (33 = Tamil Nadu)")
    ap.add_argument("--out", type=Path, default=ROOT / "datasets" / "facilities" / "wdra_tamil_nadu.csv")
    a = ap.parse_args()
    state_name = STATE_NAMES.get(a.state)
    if not state_name:
        sys.exit("Add the state's name to STATE_NAMES for geocoding.")
    rows = fetch(a.state)
    print(f"WDRA: {len(rows)} registered warehouses")
    if not rows:
        sys.exit("No rows returned; nothing written.")
    for r in rows:
        r["registered_on"], r["valid_until"] = _iso(r["registered_on"]), _iso(r["valid_until"])
        r["source"] = f"WDRA registered warehouses list ({PAGE}), fetched {date.today().isoformat()}"
    locate(rows, state_name)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    fields = COLUMNS + ["latitude", "longitude", "location_precision", "source"]
    with a.out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    placed = sum(1 for r in rows if r["latitude"] != "")
    towns = sum(1 for r in rows if r["location_precision"] == "town")
    print(f"wrote {a.out} ({placed} located: {towns} at town level, {placed - towns} at district HQ)")


if __name__ == "__main__":
    main()
