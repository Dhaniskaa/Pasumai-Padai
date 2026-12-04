from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.assistant import service
from app.database.session import get_db
from app.models import AdvisoryHistory, FarmerProfile
from app.routers.deps import farmer, optional_weather, profile_dict
from app.schemas import ChatIn, VoiceIn

router = APIRouter(prefix="/api/assistant", tags=["assistant"])


MAX_FILES = 4
LIMITS_MB = {"image": 5, "application/pdf": 10, "text": 1}
EXT_TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".gif": "image/gif",
             ".pdf": "application/pdf", ".txt": "text/plain", ".csv": "text/csv", ".md": "text/markdown"}


async def _read_files(files: list[UploadFile]) -> list[dict]:
    """Check type and size of each upload: photos (JPEG/PNG/WebP/GIF, 5 MB), PDF (10 MB), text/CSV (1 MB)."""
    if len(files) > MAX_FILES:
        raise HTTPException(422, f"Attach at most {MAX_FILES} files.")
    out = []
    for f in files:
        name = f.filename or "file"
        ext = name[name.rfind("."):].lower() if "." in name else ""
        mt = f.content_type if f.content_type in EXT_TYPES.values() else EXT_TYPES.get(ext)
        if mt is None:
            raise HTTPException(415, f"{name}: only photos (JPG, PNG, WebP), PDF, TXT or CSV files can be attached.")
        data = await f.read()
        limit = LIMITS_MB["image" if mt.startswith("image/") else "text" if mt.startswith("text/") else mt]
        if not data:
            raise HTTPException(422, f"{name} is empty.")
        if len(data) > limit * 1024 * 1024:
            raise HTTPException(413, f"{name} is larger than {limit} MB.")
        out.append({"name": name, "media_type": mt, "data": data})
    return out


async def _answer(body: ChatIn, channel: str, p: FarmerProfile, db: Session, files: list[dict] | None = None) -> dict:
    prof = profile_dict(p)
    prof.pop("onboarded", None)
    prof.update({"selected_crop": body.crop or prof.get("current_crop"), "growth_stage": body.growth_stage})
    weather = await optional_weather(db, p)
    history = db.scalars(select(AdvisoryHistory).where(AdvisoryHistory.farmer_id == p.id)
                         .order_by(AdvisoryHistory.created_at.desc()).limit(4)).all()
    res = await service.ask(body.question, body.language, prof, weather,
                            [{"question": h.question, "answer": h.answer} for h in reversed(history)], files)
    asked = body.question + (f" [{', '.join(f['name'] for f in files)}]" if files else "")
    db.add(AdvisoryHistory(farmer_id=p.id, channel=channel, language=body.language, question=asked,
                           answer=res["answer"], mode=res["mode"], sources=res["sources"]))
    db.commit()
    return {**res, "language": body.language, "weather_used": weather is not None,
            "attachments": [{"name": f["name"], "type": f["media_type"], "bytes": len(f["data"])} for f in files or []]}


@router.post("/chat")
async def chat(body: ChatIn, p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    return await _answer(body, "text", p, db)


@router.post("/ask")
async def ask_with_files(question: str = Form(min_length=1, max_length=1000), language: str = Form("en"),
                         crop: str | None = Form(None), growth_stage: str | None = Form(None),
                         files: list[UploadFile] = File(default=[]),
                         p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    """Question plus up to 4 photos or documents (multipart/form-data); Claude reads them with the farm context."""
    try:
        body = ChatIn(question=question, language=language, crop=crop, growth_stage=growth_stage)
    except ValidationError as e:
        raise HTTPException(422, e.errors(include_url=False, include_context=False)) from e
    return await _answer(body, "text", p, db, await _read_files(files))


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
