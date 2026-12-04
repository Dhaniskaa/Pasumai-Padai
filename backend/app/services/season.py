"""Sowing season from place and date: Tamil Nadu pattam names in Tamil Nadu, kharif / rabi / summer elsewhere."""
from datetime import date

# Month -> season. Tamil Nadu paddy seasons: Kuruvai (Jun-Jul sowing), Samba (Aug-Sep), Thaladi (Oct-Nov),
# Navarai (Dec-Feb); Mar-May is the summer (Chithirai) season.
TN = {1: "navarai", 2: "navarai", 3: "summer", 4: "summer", 5: "summer", 6: "kuruvai", 7: "kuruvai",
      8: "samba", 9: "samba", 10: "thaladi", 11: "thaladi", 12: "navarai"}
INDIA = {1: "rabi", 2: "rabi", 3: "summer", 4: "summer", 5: "summer", 6: "kharif", 7: "kharif", 8: "kharif",
         9: "kharif", 10: "rabi", 11: "rabi", 12: "rabi"}


def current(state: str | None, today: date | None = None) -> dict:
    today = today or date.today()
    in_tn = (state or "Tamil Nadu").strip().lower() == "tamil nadu"
    return {"season": (TN if in_tn else INDIA)[today.month], "system": "tamil_nadu" if in_tn else "india",
            "month": today.month, "state": state or "Tamil Nadu"}
