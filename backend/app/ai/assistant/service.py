"""Grounded farm assistant: retrieval + farmer context + Claude, with a labelled offline fallback."""
import base64
import json

import httpx

from app.ai.assistant import retrieval
from app.core.config import get_settings

API_URL = "https://api.anthropic.com/v1/messages"

SYSTEM = """You are AgriMate, a farming assistant for small farmers in Tamil Nadu, India.
Rules you must follow:
- Answer in {language_name} only, in short simple sentences a farmer can follow by ear (it may be read aloud). Use at most 6 sentences or a short list.
- Use ONLY the facts in <knowledge>, <farmer> and <weather>. If they do not contain the answer, say you do not have verified information and suggest the block Agricultural Officer, the nearest KVK, or the Kisan Call Centre 1800-180-1551.
- Never invent government schemes, subsidy amounts, eligibility rules, legal rights, prices, or pesticide/fertiliser names or doses. For chemical control, tell the farmer to get a label-approved recommendation from the Agriculture Department or KVK.
- Weather in <weather> is a forecast from Open-Meteo, not a measurement in the field. Say "forecast" when you use it.
- Costs in the knowledge base are estimates; call them estimates.
- Prefer low-cost, water-saving, sustainable practices.
- Scheme information is general guidance, not legal advice; point to the official source.
- The farmer may attach photos or documents. Describe only what you can actually see or read in them. A photo of a sick plant can only suggest a possible cause: say so, and ask them to confirm with the KVK or Agriculture Officer before spraying anything. Never guess unreadable numbers in a document."""

IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
TEXT_TYPES = {"text/plain", "text/csv", "text/markdown"}


def attachment_blocks(files: list[dict]) -> list[dict]:
    """Claude content blocks for {name, media_type, data: bytes} files: images, PDFs and plain-text documents."""
    blocks = []
    for f in files:
        mt = f["media_type"]
        if mt in IMAGE_TYPES:
            blocks.append({"type": "image", "source": {"type": "base64", "media_type": mt, "data": base64.b64encode(f["data"]).decode()}})
        elif mt == "application/pdf":
            blocks.append({"type": "document", "title": f["name"][:200],
                           "source": {"type": "base64", "media_type": mt, "data": base64.b64encode(f["data"]).decode()}})
        elif mt in TEXT_TYPES:
            blocks.append({"type": "document", "title": f["name"][:200],
                           "source": {"type": "text", "media_type": "text/plain", "data": f["data"].decode("utf-8", errors="replace")}})
    return blocks


def _context(question: str, farmer: dict, weather: dict | None) -> tuple[str, list[dict]]:
    hits = retrieval.search(question, k=6)
    kb = "\n".join(f"[{i + 1}] {h['title']}: {h['text']} (source: {h['source']})" for i, h in enumerate(hits))
    wx = "unavailable"
    if weather:
        wx = json.dumps({"current": weather["current"], "next_3_days": weather["daily"][:3]}, ensure_ascii=False)
    ctx = f"<knowledge>\n{kb or 'none found'}\n</knowledge>\n<farmer>{json.dumps(farmer, ensure_ascii=False)}</farmer>\n<weather>{wx}</weather>"
    return ctx, hits


def _offline(question: str, hits: list[dict], lang: str, reason: str, files: list[dict] | None = None) -> dict:
    head = {
        "en": "Offline answer (limited): the AI service is not available, so here is the closest verified information.",
        "ta": "ஆஃப்லைன் பதில் (வரம்புக்குட்பட்டது): AI சேவை இப்போது கிடைக்கவில்லை. நெருக்கமான சரிபார்க்கப்பட்ட தகவல் இதோ.",
    }[lang]
    if files:
        names = ", ".join(f["name"] for f in files)
        head += {"en": f"\nYour files ({names}) were received but cannot be read offline.",
                 "ta": f"\nஉங்கள் கோப்புகள் ({names}) கிடைத்தன, ஆனால் ஆஃப்லைனில் படிக்க முடியாது."}[lang]
    body = "\n".join(f"• {h[lang]}" for h in hits[:3]) or {
        "en": "No matching information found. Call the Kisan Call Centre 1800-180-1551.",
        "ta": "பொருத்தமான தகவல் இல்லை. கிசான் கால் சென்டர் 1800-180-1551 அழைக்கவும்.",
    }[lang]
    return {"answer": f"{head}\n{body}", "mode": "offline", "reason": reason, "sources": _sources(hits)}


def _sources(hits):
    return [{"title": h["title"], "source": h["source"]} for h in hits]


async def ask(question: str, lang: str, farmer: dict, weather: dict | None, history: list[dict] | None = None,
              files: list[dict] | None = None) -> dict:
    s = get_settings()
    ctx, hits = _context(question, farmer, weather)
    if not s.anthropic_api_key:
        return _offline(question, hits, lang, "ANTHROPIC_API_KEY not configured on the server", files)
    messages = []
    for h in (history or [])[-4:]:
        messages += [{"role": "user", "content": h["question"]}, {"role": "assistant", "content": h["answer"]}]
    text_block = {"type": "text", "text": f"{ctx}\n\nFarmer's question: {question}"}
    # Attachments go before the question text, as the API recommends for images and documents.
    messages.append({"role": "user", "content": [*attachment_blocks(files or []), text_block]})
    body = {
        "model": s.anthropic_model, "max_tokens": 4000,
        "system": SYSTEM.format(language_name="Tamil (தமிழ்)" if lang == "ta" else "simple English"),
        "messages": messages,
    }
    headers = {"x-api-key": s.anthropic_api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
    try:
        async with httpx.AsyncClient(timeout=90 if files else 45) as client:
            r = await client.post(API_URL, json=body, headers=headers)
            r.raise_for_status()
            data = r.json()
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text").strip()
        if not text:
            raise ValueError("empty response")
    except (httpx.HTTPError, ValueError, KeyError) as e:
        status = getattr(getattr(e, "response", None), "status_code", None)
        return _offline(question, hits, lang, f"AI service error ({status or type(e).__name__})", files)
    return {"answer": text, "mode": "llm", "sources": _sources(hits)}
