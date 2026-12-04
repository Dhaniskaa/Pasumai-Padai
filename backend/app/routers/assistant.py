from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.assistant import service
from app.database.session import get_db
from app.models import AdvisoryHistory, FarmerProfile
from app.routers.deps import farmer, optional_weather, profile_dict
from app.schemas import ChatIn, VoiceIn

router = APIRouter(prefix="/api/assistant", tags=["assistant"])


async def _answer(body: ChatIn, channel: str, p: FarmerProfile, db: Session) -> dict:
    prof = profile_dict(p)
    prof.pop("onboarded", None)
    prof.update({"selected_crop": body.crop or prof.get("current_crop"), "growth_stage": body.growth_stage})
    weather = await optional_weather(db, p)
    history = db.scalars(select(AdvisoryHistory).where(AdvisoryHistory.farmer_id == p.id)
                         .order_by(AdvisoryHistory.created_at.desc()).limit(4)).all()
    res = await service.ask(body.question, body.language, prof, weather,
                            [{"question": h.question, "answer": h.answer} for h in reversed(history)])
    db.add(AdvisoryHistory(farmer_id=p.id, channel=channel, language=body.language, question=body.question,
                           answer=res["answer"], mode=res["mode"], sources=res["sources"]))
    db.commit()
    return {**res, "language": body.language, "weather_used": weather is not None}


@router.post("/chat")
async def chat(body: ChatIn, p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    return await _answer(body, "text", p, db)


@router.post("/voice")
async def voice(body: VoiceIn, p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    """Device speech-to-text transcript in, answer text out; the device speaks it (TTS)."""
    return await _answer(body, "voice", p, db)


@router.get("/history")
def history(p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    rows = db.scalars(select(AdvisoryHistory).where(AdvisoryHistory.farmer_id == p.id)
                      .order_by(AdvisoryHistory.created_at.desc()).limit(30)).all()
    return [{"id": r.id, "question": r.question, "answer": r.answer, "mode": r.mode, "language": r.language,
             "created_at": r.created_at.isoformat()} for r in rows]
