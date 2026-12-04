"""Daily mandi prices from data.gov.in (Agmarknet: "Current Daily Price of Various Commodities from Various Markets").

The whole day's list (~11,000 rows, Rs per quintal) is fetched once and cached for CACHE_HOURS, then
filtered locally by commodity and the farmer's district / state. No price is ever guessed: if the key is
missing, the service is down, or no market reported the commodity today, callers get None.

The fetch runs in a background thread, so a slow or down data.gov.in never holds up a request for more
than the few seconds a caller chooses to wait; after a failure it is not retried for RETRY_MINUTES.

Every good download is also saved to datasets/market/mandi_prices_latest.json. When data.gov.in cannot be
reached, that file is served instead; each price keeps its own arrival date, so the app shows how old it is.
"""
import json
import logging
import statistics
import threading
import time
from datetime import datetime, timezone

import httpx

from app.core.config import REPO_DIR, get_settings

RESOURCE_URL = "https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070"
PAGE = 5_000
PAGE_TRIES = 3
CACHE_HOURS = 3
RETRY_MINUTES = 10
REQUEST_TIMEOUT = 60  # a 10,000-row page takes about 10 s
SOURCE = "Agmarknet daily mandi prices via data.gov.in"
# data.gov.in stalls requests that carry the default "python-httpx" User-Agent (no answer until timeout),
# while the same request with an app name answers in about a second.
HEADERS = {"User-Agent": "AgriMate-AI/1.0 (farm advisory app)", "Accept": "application/json"}
SNAPSHOT = REPO_DIR / "datasets" / "market" / "mandi_prices_latest.json"

log = logging.getLogger("uvicorn.error")
_lock = threading.Lock()
_cache: dict = {"at": 0.0, "rows": None, "failed_at": 0.0, "thread": None, "saved_at": None}


def _norm(s: str | None) -> str:
    return (s or "").strip().lower()


def _fetch_all(key: str) -> list[dict]:
    rows, offset = [], 0
    with httpx.Client(timeout=REQUEST_TIMEOUT, headers=HEADERS) as client:
        while True:
            for attempt in range(PAGE_TRIES):  # data.gov.in sometimes closes the connection mid-page
                try:
                    r = client.get(RESOURCE_URL, params={"api-key": key, "format": "json", "limit": PAGE, "offset": offset})
                    r.raise_for_status()
                    data = r.json()
                    break
                except (httpx.TransportError, ValueError):
                    if attempt == PAGE_TRIES - 1:
                        raise
                    time.sleep(2)
            batch = data.get("records") or []
            rows += batch
            offset += len(batch)
            if not batch or offset >= int(data.get("total") or 0):
                return rows


def _refresh(key: str):
    t = time.time()
    try:
        rows = _fetch_all(key)
        with _lock:
            _cache.update(rows=rows, at=time.time(), failed_at=0.0, saved_at=None)
        _save_snapshot(rows)
        log.info("mandi prices: %d rows from data.gov.in in %.0f s", len(rows), time.time() - t)
    except Exception as e:  # noqa: BLE001  (any failure: keep serving the last good copy, retry later)
        log.warning("mandi prices: download failed after %.0f s (%s: %s); retry in %d min",
                    time.time() - t, type(e).__name__, str(e)[:120].replace(key, "<key>"), RETRY_MINUTES)
        with _lock:
            _cache["failed_at"] = time.time()


def _save_snapshot(rows: list[dict]):
    try:
        SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
        tmp = SNAPSHOT.with_suffix(".tmp")
        tmp.write_text(json.dumps({"fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                   "source": SOURCE, "rows": rows}, ensure_ascii=False), encoding="utf-8")
        tmp.replace(SNAPSHOT)
    except OSError:
        pass  # the live copy in memory still works


def _load_snapshot() -> tuple[list[dict] | None, str | None]:
    try:
        d = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
        return d.get("rows") or None, d.get("fetched_at")
    except (OSError, ValueError):
        return None, None


def status() -> dict:
    """Where the prices come from right now: live download, the saved file, or nothing."""
    with _lock:
        rows, saved = _cache["rows"], _cache.get("saved_at")
    with _lock:
        t = _cache["thread"]
    return {"configured": bool(get_settings().data_gov_in_api_key), "rows": len(rows or []),
            "from_saved_file": bool(saved), "saved_at": saved, "live_loading": bool(t and t.is_alive())}


def records(wait: float = 0) -> list[dict] | None:
    """Today's rows from the cache; starts a background refresh when stale and waits up to `wait` seconds for it.
    None when no key is configured, or nothing has been fetched yet (service slow or down)."""
    key = get_settings().data_gov_in_api_key
    if not key:
        return None
    now = time.time()
    with _lock:
        fresh = _cache["rows"] is not None and now - _cache["at"] < CACHE_HOURS * 3600
        t = _cache["thread"]
        if not fresh and not (t and t.is_alive()) and now - _cache["failed_at"] > RETRY_MINUTES * 60:
            t = _cache["thread"] = threading.Thread(target=_refresh, args=(key,), daemon=True, name="mandi-prices")
            t.start()
    if not fresh and wait and t and t.is_alive():
        t.join(wait)
    with _lock:
        if _cache["rows"] is None and (t is None or not t.is_alive()):
            rows, saved = _load_snapshot()  # live download failed: serve the last saved day
            if rows:
                _cache.update(rows=rows, at=0.0, saved_at=saved)  # at=0: still stale, so live refresh keeps trying
        return _cache["rows"]


def price(commodities: list[str], state: str | None, district: str | None, rows: list[dict] | None = None) -> dict | None:
    """Median modal price (Rs/quintal) for the commodity, nearest level first: district, state, all India."""
    rows = records(wait=5) if rows is None else rows
    if not rows or not commodities:
        return None
    wanted = {_norm(c) for c in commodities}
    hits = [r for r in rows if _norm(r.get("commodity")) in wanted and r.get("modal_price")]
    if not hits:
        return None
    levels = [("district", lambda r: district and _norm(r.get("district")) == _norm(district) and _norm(r.get("state")) == _norm(state)),
              ("state", lambda r: state and _norm(r.get("state")) == _norm(state)),
              ("india", lambda r: True)]
    for level, match in levels:
        sel = [r for r in hits if match(r)]
        if sel:
            modal = statistics.median(float(r["modal_price"]) for r in sel)
            best = min(sel, key=lambda r: abs(float(r["modal_price"]) - modal))
            return {
                "modal_inr_per_quintal": round(modal), "per_kg_inr": round(modal / 100, 2),
                "min_inr_per_quintal": round(min(float(r["min_price"]) for r in sel)),
                "max_inr_per_quintal": round(max(float(r["max_price"]) for r in sel)),
                "level": level, "markets": len(sel), "example_market": f"{best['market']}, {best['district']}",
                "state": best["state"], "date": best["arrival_date"], "commodity": best["commodity"], "source": SOURCE,
            }
    return None


def clear_cache():
    with _lock:
        _cache.update(at=0.0, rows=None, failed_at=0.0, thread=None, saved_at=None)
