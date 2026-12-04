from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.assistant import service
from app.database.session import get_db
from app.models import AdvisoryHistory, ChatDocument, FarmerProfile
from app.routers.deps import farmer, optional_weather, profile_dict
from app.schemas import ChatIn, VoiceIn

router = APIRouter(prefix="/api/assistant", tags=["assistant"])

MAX_DOCUMENTS = 5          # kept per farmer; every question can use all of them
MAX_FILES_PER_UPLOAD = 4
LIMITS_MB = {"image": 5, "application/pdf": 10, "text": 1}
EXT_TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".gif": "image/gif",
             ".pdf": "application/pdf", ".txt": "text/plain", ".csv": "text/csv", ".md": "text/markdown"}


async def _read_files(files: list[UploadFile]) -> list[dict]:
    """Check type and size of each upload: photos (JPEG/PNG/WebP/GIF, 5 MB), PDF (10 MB), text/CSV (1 MB)."""
    if len(files) > MAX_FILES_PER_UPLOAD:
        raise HTTPException(422, f"Attach at most {MAX_FILES_PER_UPLOAD} files at a time.")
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
        out.append({"name": name[:200], "media_type": mt, "data": data})
    return out


def _doc_view(d: ChatDocument) -> dict:
    return {"id": d.id, "name": d.name, "media_type": d.media_type, "size_bytes": d.size_bytes,
            "readable_offline": bool(d.text), "created_at": d.created_at.isoformat() if d.created_at else None}


def _docs(db: Session, p: FarmerProfile) -> list[ChatDocument]:
    return db.scalars(select(ChatDocument).where(ChatDocument.farmer_id == p.id).order_by(ChatDocument.id)).all()


def _save_docs(db: Session, p: FarmerProfile, files: list[dict]) -> list[ChatDocument]:
    have = db.scalar(select(func.count()).select_from(ChatDocument).where(ChatDocument.farmer_id == p.id))
    if have + len(files) > MAX_DOCUMENTS:
        raise HTTPException(422, f"You can keep {MAX_DOCUMENTS} files in the chat. Remove one to add another.")
    rows = [ChatDocument(farmer_id=p.id, name=f["name"], media_type=f["media_type"], size_bytes=len(f["data"]), data=f["data"],
                         text=service.extract_text(f["name"], f["media_type"], f["data"])) for f in files]
    db.add_all(rows)
    db.commit()
    return rows


async def _answer(body: ChatIn, channel: str, p: FarmerProfile, db: Session) -> dict:
    prof = profile_dict(p)
    prof.pop("onboarded", None)
    prof.update({"selected_crop": body.crop or prof.get("current_crop"), "growth_stage": body.growth_stage})
    weather = await optional_weather(db, p)
    history = db.scalars(select(AdvisoryHistory).where(AdvisoryHistory.farmer_id == p.id)
                         .order_by(AdvisoryHistory.created_at.desc(), AdvisoryHistory.id.desc()).limit(6)).all()
    docs = _docs(db, p)
    files = [{"name": d.name, "media_type": d.media_type, "data": d.data, "text": d.text} for d in docs]
    res = await service.ask(body.question, body.language, prof, weather,
                            [{"question": h.question, "answer": h.answer} for h in reversed(history)], files)
    db.add(AdvisoryHistory(farmer_id=p.id, channel=channel, language=body.language, question=body.question,
                           answer=res["answer"], mode=res["mode"], sources=res["sources"]))
    db.commit()
    return {**res, "language": body.language, "weather_used": weather is not None,
            "documents_used": [d.name for d in docs]}


@router.get("/status")
async def assistant_status():
    """Whether answers come from Claude (online), the local Ollama model, or the offline knowledge base, and why."""
    return await service.status()


@router.post("/chat")
async def chat(body: ChatIn, p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    """Answer a question with the farm profile, weather, knowledge base and the farmer's saved documents."""
    return await _answer(body, "text", p, db)


@router.post("/voice")
async def voice(body: VoiceIn, p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    """Device speech-to-text transcript in, answer text out; the device speaks it (TTS)."""
    return await _answer(body, "voice", p, db)


@router.get("/documents")
def list_documents(p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    return {"items": [_doc_view(d) for d in _docs(db, p)], "max": MAX_DOCUMENTS}


@router.post("/documents", status_code=201)
async def add_documents(files: list[UploadFile] = File(...), p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    """Save photos / documents for the chat; every later question can use them until they are removed."""
    _save_docs(db, p, await _read_files(files))
    return {"items": [_doc_view(d) for d in _docs(db, p)], "max": MAX_DOCUMENTS}


@router.delete("/documents/{doc_id}", status_code=204)
def delete_document(doc_id: int, p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    d = db.get(ChatDocument, doc_id)
    if d is None or d.farmer_id != p.id:
        raise HTTPException(404, "Document not found")
    db.delete(d)
    db.commit()


@router.post("/ask")
async def ask_with_files(question: str = Form(min_length=1, max_length=1000), language: str = Form("en"),
                         crop: str | None = Form(None), growth_stage: str | None = Form(None),
                         files: list[UploadFile] = File(default=[]),
                         p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    """One step: save the attached files (multipart/form-data) and answer the question with all saved files."""
    try:
        body = ChatIn(question=question, language=language, crop=crop, growth_stage=growth_stage)
    except ValidationError as e:
        raise HTTPException(422, e.errors(include_url=False, include_context=False)) from e
    added = _save_docs(db, p, await _read_files(files)) if files else []
    res = await _answer(body, "text", p, db)
    return {**res, "attachments": [{"name": d.name, "type": d.media_type, "bytes": d.size_bytes} for d in added]}


@router.get("/history")
def history(p: FarmerProfile = Depends(farmer), db: Session = Depends(get_db)):
    rows = db.scalars(select(AdvisoryHistory).where(AdvisoryHistory.farmer_id == p.id)
                      .order_by(AdvisoryHistory.created_at.desc()).limit(30)).all()
    return [{"id": r.id, "question": r.question, "answer": r.answer, "mode": r.mode, "language": r.language,
             "created_at": r.created_at.isoformat()} for r in rows]
