"""Import VERIFIED storage facilities or markets from a CSV you obtained from an official source.

    python scripts/import_facilities.py storage datasets/facilities/storage.csv
    python scripts/import_facilities.py markets datasets/facilities/markets.csv

Required columns: name, latitude, longitude, source
Optional: district, verified_on (YYYY-MM-DD); storage: operator, capacity_tonnes, contact; markets: market_type
Rows without a source are rejected. Re-running appends; use --replace to clear the table first.
"""
import argparse
import csv
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.database.session import SessionLocal  # noqa: E402
from app.models import MarketInformation, StorageFacility  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=["storage", "markets"])
    ap.add_argument("csv", type=Path)
    ap.add_argument("--replace", action="store_true")
    a = ap.parse_args()
    model = StorageFacility if a.kind == "storage" else MarketInformation
    cols = {c.name for c in model.__table__.columns} - {"id"}
    rows, rejected = [], 0
    with a.csv.open(encoding="utf-8-sig") as f:
        for i, r in enumerate(csv.DictReader(f), start=2):
            if not (r.get("name") and r.get("latitude") and r.get("longitude") and r.get("source")):
                print(f"line {i}: missing name/latitude/longitude/source, skipped")
                rejected += 1
                continue
            d = {k: (v.strip() or None) for k, v in r.items() if k in cols and v is not None}
            d["latitude"], d["longitude"] = float(d["latitude"]), float(d["longitude"])
            if d.get("capacity_tonnes"):
                d["capacity_tonnes"] = float(d["capacity_tonnes"])
            if d.get("verified_on"):
                d["verified_on"] = date.fromisoformat(d["verified_on"])
            rows.append(model(**d))
    with SessionLocal() as db:
        if a.replace:
            db.query(model).delete()
        db.add_all(rows)
        db.commit()
    print(f"imported {len(rows)}, rejected {rejected}")


if __name__ == "__main__":
    main()
