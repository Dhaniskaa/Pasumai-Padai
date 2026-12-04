from datetime import date, timedelta

from app.models import DailyTask, FarmingSchedule
from app.services import knowledge


def build(farmer_id: int, crop: str, sowing: date) -> FarmingSchedule:
    info = knowledge.crop(crop)
    if info is None:
        raise ValueError(f"Unknown crop '{crop}'")
    duration = min(sum(info["duration_days"]) // 2, 365)
    sched = FarmingSchedule(farmer_id=farmer_id, crop=crop, sowing_date=sowing)
    for t in knowledge.load("schedule_template")["tasks"]:
        offset = t["day"] if "day" in t else round(t["frac"] * duration)
        sched.tasks.append(DailyTask(
            due_date=sowing + timedelta(days=offset), stage=t["stage"],
            title_en=t["title_en"], title_ta=t["title_ta"], detail_en=t["detail_en"], detail_ta=t["detail_ta"],
            weather_sensitive=t.get("weather_sensitive", False),
        ))
    return sched


def weather_flags(tasks: list[DailyTask], weather: dict | None) -> dict[int, dict]:
    if not weather:
        return {}
    rainy = {d["date"]: d["rain_prob"] for d in weather["daily"] if (d["rain_prob"] or 0) >= 60}
    return {
        t.id: {"rain_prob": rainy[t.due_date.isoformat()],
               "en": "Rain forecast: consider moving this task.", "ta": "மழை முன்னறிவிப்பு: இந்த வேலையை மாற்றலாம்."}
        for t in tasks if t.weather_sensitive and not t.completed and t.due_date.isoformat() in rainy
    }
