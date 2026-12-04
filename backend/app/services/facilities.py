"""Load the official WDRA registered-warehouse list (datasets/facilities/wdra_*.csv) into storage_facilities.

The CSV is produced by scripts/fetch_wdra_warehouses.py from the public WDRA list. It is re-loaded only when
the file changes (different fetch date or row count), so startup stays fast.
"""
import csv
from datetime import date
from pathlib import Path

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import REPO_DIR
from app.models import StorageFacility

FACILITIES_DIR = REPO_DIR / "datasets" / "facilities"


def _d(s: str | None) -> date | None:
    try:
        return date.fromisoformat(s) if s else None
    except ValueError:
        return None


def _f(s: str | None) -> float | None:
    try:
        return float(s) if s not in (None, "") else None
    except ValueError:
        return None


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig") as f:
        rows = [r for r in csv.DictReader(f) if r.get("latitude") and r.get("longitude") and r.get("source")]
    return [{
        "name": r["name"][:200], "operator": (r.get("whm_name") or None) and r["whm_name"][:200],
        "district": r.get("district") or None, "latitude": float(r["latitude"]), "longitude": float(r["longitude"]),
        "capacity_tonnes": _f(r.get("capacity_tonnes")), "contact": (r.get("contact") or None) and r["contact"][:120],
        "source": r["source"][:300], "verified_on": _d(r["source"].rsplit("fetched ", 1)[-1].strip()),
        "external_id": r.get("wh_id") or None, "address": r.get("address") or None, "status": r.get("status") or None,
        "valid_until": _d(r.get("valid_until")), "location_precision": r.get("location_precision") or None,
    } for r in rows]


def load_wdra(db: Session, folder: Path = FACILITIES_DIR) -> int:
    """Replace the WDRA rows when the CSV differs from what is loaded. Returns rows loaded now (0 = unchanged)."""
    loaded = 0
    for path in sorted(folder.glob("wdra_*.csv")):
        rows = read_csv(path)
        if not rows:
            continue
        src = rows[0]["source"]
        have = db.scalar(select(func.count()).select_from(StorageFacility).where(StorageFacility.source == src))
        if have == len(rows):
            continue
        db.execute(delete(StorageFacility).where(StorageFacility.source.like("WDRA registered warehouses list%"),
                                                 StorageFacility.district.in_({r["district"] for r in rows if r["district"]})))
        db.add_all(StorageFacility(**r) for r in rows)
        db.commit()
        loaded += len(rows)
    return loaded
