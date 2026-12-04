"""Government schemes, daily schedule, cattle and sustainable farming endpoints."""
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models import (CattleInformation, CattleMilkRecord, CattleReminder, DailyTask, FarmerProfile, FarmingSchedule,
                        GovernmentScheme)
from app.routers.deps import farmer, optional_weather, profile_dict
from app.schemas import CattleIn, CattleUpdate, MilkIn, ReminderIn, ScheduleIn, TaskCompleteIn
from app.services import knowledge, livestock, market
from app.services import schedule as schedule_service

router = APIRouter(prefix="/api", tags=["farm life"])


# ---- Schemes -----------------------------------------------------------
def _scheme_view(s: dict, lang: str) -> dict:
    f = lambda k: knowledge.pick(s, k, lang)  # noqa: E731
    return {"key": s["key"], "level": s["level"], "category": s["category"], "name": f("name"), "objective": f("objective"),
            "eligibility": f("eligibility"), "benefits": f("benefits"), "apply": f("apply"),
            "documents": s.get(f"documents_{lang}") or s.get("documents_en"), "official_source": s["official_source"],
            "last_verified": s["last_verified"]}


@router.get("/schemes")
def schemes(lang: str = "en", category: str | None = None, db: Session = Depends(get_db)):
    q = select(GovernmentScheme)
    if category:
        q = q.where(GovernmentScheme.category == category)
    meta = knowledge.load("schemes")["_meta"]
    return {"items": [_scheme_view(r.data, lang) for r in db.scalars(q.order_by(GovernmentScheme.level, GovernmentScheme.id))],
            "status": meta["status"], "disclaimer": meta[f"disclaimer_{'ta' if lang == 'ta' else 'en'}"]}


@router.get("/schemes/eligible")
def schemes_eligible(lang: str = "en", p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    prof = profile_dict(p)
    facts = {"farmer": bool(prof["is_farmer"]), "land": bool(prof["area_acres"]),
             "water": prof["water_source"] not in (None, "rainfed", "none")}
    items = []
    for r in db.scalars(select(GovernmentScheme)):
        rules = r.data.get("rules", {})
        if rules and all(facts.get(k, False) for k, need in rules.items() if need):
            items.append(_scheme_view(r.data, lang))
    return {"items": items, "state": prof["state"], "district": prof["district"],
            "note": "These may apply to you based on your profile. Final eligibility is decided by the department; check the official source."}


# ---- Schedule ----------------------------------------------------------
def _task_view(t: DailyTask, lang: str, flag: dict | None) -> dict:
    return {"id": t.id, "due_date": t.due_date.isoformat(), "stage": t.stage, "completed": t.completed,
            "title": t.title_ta if lang == "ta" else t.title_en, "detail": t.detail_ta if lang == "ta" else t.detail_en,
            "weather_warning": (flag[lang] if lang in flag else flag["en"]) if flag else None}


@router.post("/schedule", status_code=201)
def create_schedule(body: ScheduleIn, p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    db.execute(update(FarmingSchedule).where(FarmingSchedule.farmer_id == p.id).values(active=False))
    try:
        sched = schedule_service.build(p.id, body.crop, body.sowing_date)
    except ValueError as e:
        raise HTTPException(422, str(e))
    p.current_crop = body.crop
    db.add(sched)
    db.commit()
    return {"id": sched.id, "tasks": len(sched.tasks)}


@router.get("/schedule")
async def get_schedule(lang: str = "en", p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    sched = db.scalar(select(FarmingSchedule).where(FarmingSchedule.farmer_id == p.id, FarmingSchedule.active))
    if sched is None:
        return {"schedule": None}
    flags = schedule_service.weather_flags(sched.tasks, await optional_weather(db, p))
    done = sum(t.completed for t in sched.tasks)
    today = date.today()
    crop = knowledge.crop(sched.crop) or {}
    return {"schedule": {"id": sched.id, "crop": sched.crop, "crop_name": knowledge.pick(crop, "name", lang) if crop else sched.crop,
                         "sowing_date": sched.sowing_date.isoformat(), "day": (today - sched.sowing_date).days,
                         "progress": round(done / len(sched.tasks), 3) if sched.tasks else 0, "done": done, "total": len(sched.tasks)},
            "today": [_task_view(t, lang, flags.get(t.id)) for t in sched.tasks if t.due_date == today],
            "overdue": [_task_view(t, lang, flags.get(t.id)) for t in sched.tasks if t.due_date < today and not t.completed],
            "upcoming": [_task_view(t, lang, flags.get(t.id)) for t in sched.tasks if t.due_date > today][:8],
            "all": [_task_view(t, lang, flags.get(t.id)) for t in sched.tasks],
            "note": knowledge.load("schedule_template")["_meta"]["note"]}


@router.post("/schedule/tasks/complete")
def complete_task(body: TaskCompleteIn, p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    t = db.get(DailyTask, body.task_id)
    if t is None or t.schedule.farmer_id != p.id:
        raise HTTPException(404, "Task not found")
    t.completed = body.completed
    t.completed_at = datetime.now(timezone.utc) if body.completed else None
    db.commit()
    return {"id": t.id, "completed": t.completed}


# ---- Cattle ------------------------------------------------------------
OUTPUT_FIELDS = ("product", "output_qty", "output_period", "sale_price_inr", "cost_month_inr")


def _cattle_view(c: CattleInformation, fish_price: dict | None = None) -> dict:
    g = {"cattle_type": c.cattle_type, "count": c.count, **{f: getattr(c, f) for f in OUTPUT_FIELDS}}
    return {"id": c.id, "cattle_type": c.cattle_type, "breed": c.breed, "count": c.count, "vet_name": c.vet_name,
            "vet_phone": c.vet_phone, "notes": c.notes, **{f: getattr(c, f) for f in OUTPUT_FIELDS},
            "economics": livestock.economics(g, fish_price),
            "reminders": [{"id": r.id, "kind": r.kind, "title": r.title, "due_date": r.due_date.isoformat(), "done": r.done} for r in c.reminders],
            "milk": [{"id": m.id, "day": m.day.isoformat(), "litres": m.litres} for m in c.milk[:14]]}


def _own_cattle(db: Session, p: FarmerProfile, cattle_id: int) -> CattleInformation:
    c = db.get(CattleInformation, cattle_id)
    if c is None or c.farmer_id != p.id:
        raise HTTPException(404, "Cattle record not found")
    return c


def _fish_price(p: FarmerProfile, rows) -> dict | None:
    """Today's mandi fish price near the farmer, only looked up when they keep fish."""
    if not any(c.cattle_type == "fish" for c in rows):
        return None
    return market.price(["Fish"], p.state or "Tamil Nadu", p.district)


@router.get("/livestock/types")
def livestock_types(lang: str = Query("en")):
    return {"types": livestock.types(lang), "status": knowledge.load("livestock")["_meta"]["status"]}


@router.get("/cattle")
def list_cattle(lang: str = Query("en"), p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    rows = db.scalars(select(CattleInformation).where(CattleInformation.farmer_id == p.id).order_by(CattleInformation.id)).all()
    fish = _fish_price(p, rows)
    groups = [{"cattle_type": c.cattle_type, "count": c.count, **{f: getattr(c, f) for f in OUTPUT_FIELDS}} for c in rows]
    return {"enabled": p.has_cattle, "items": [_cattle_view(c, fish) for c in rows],
            "summary": livestock.summary(groups, p.land.area_acres if p.land else None, lang, fish),
            "defaults_note": knowledge.load("livestock")["_meta"]["status"],
            "note": "Records and reminders only. For any illness, contact your veterinarian; this app gives no diagnosis or medicine."}


@router.post("/cattle", status_code=201)
def add_cattle(body: CattleIn, p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    c = CattleInformation(farmer_id=p.id, **body.model_dump())
    p.has_cattle = True
    db.add(c)
    db.commit()
    return _cattle_view(c)


@router.patch("/cattle/{cattle_id}")
def edit_cattle(cattle_id: int, body: CattleUpdate, p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    c = _own_cattle(db, p, cattle_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        if k == "count" and v is None:
            continue
        setattr(c, k, v)
    db.commit()
    return _cattle_view(c)


@router.delete("/cattle/{cattle_id}", status_code=204)
def delete_cattle(cattle_id: int, p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    db.delete(_own_cattle(db, p, cattle_id))
    db.commit()


@router.post("/cattle/{cattle_id}/reminders", status_code=201)
def add_reminder(cattle_id: int, body: ReminderIn, p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    c = _own_cattle(db, p, cattle_id)
    c.reminders.append(CattleReminder(**body.model_dump()))
    db.commit()
    return _cattle_view(c)


@router.post("/cattle/{cattle_id}/reminders/{reminder_id}/done")
def reminder_done(cattle_id: int, reminder_id: int, p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    c = _own_cattle(db, p, cattle_id)
    r = next((r for r in c.reminders if r.id == reminder_id), None)
    if r is None:
        raise HTTPException(404, "Reminder not found")
    r.done = not r.done
    db.commit()
    return _cattle_view(c)


@router.post("/cattle/{cattle_id}/milk", status_code=201)
def add_milk(cattle_id: int, body: MilkIn, p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    c = _own_cattle(db, p, cattle_id)
    c.milk.append(CattleMilkRecord(**body.model_dump()))
    db.commit()
    db.refresh(c)
    return _cattle_view(c)


# ---- Sustainable farming ----------------------------------------------
@router.get("/sustainable")
def sustainable(lang: str = Query("en")):
    kb = knowledge.load("sustainable")
    return {"source": kb["_meta"]["source"],
            "items": [{"key": x["key"], "title": knowledge.pick(x, "title", lang), "body": knowledge.pick(x, "body", lang),
                       "caution": knowledge.pick(x, "caution", lang)} for x in kb["practices"]]}
