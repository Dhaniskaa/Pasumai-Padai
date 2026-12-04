"""AgriMate chat assistant: Claude (online) or a free local model (Ollama), with the farm profile, weather,
verified knowledge and the farmer's own photos and documents; a labelled offline answer when no AI can be reached.

Claude needs ANTHROPIC_API_KEY on the server (and internet). The local model needs OLLAMA_URL and Ollama running
with the model downloaded; it then works without internet. Without either, the answer comes from the verified
knowledge base, plus the passages of the farmer's PDFs / text files that best match the question.
"""
import base64
import io
import json
import re

import anthropic
import httpx

from app.ai.assistant import retrieval
from app.core.config import get_settings

MAX_TOKENS = 16000
EFFORT = "medium"
FALLBACK_BETA = "server-side-fallback-2026-07-01"

SYSTEM = """You are AgriMate, a friendly assistant inside a farming app for small farmers in Tamil Nadu, India.
Answer every question the farmer asks: crops, soil, water, weather, pests and diseases, livestock, markets and prices, storage, loans and schemes, their own photos and documents, and everyday questions too.

How to answer:
- Answer in {language_name} only, in short simple sentences a farmer can follow by ear (the answer may be read aloud). Keep it to about 8 sentences or a short list, unless the farmer asks for detail or for a full summary of a document.
- Use the facts in <knowledge>, <farmer> and <weather> first. When they do not cover the question, answer from your general knowledge and say plainly that it is general advice to check locally.
- Never invent government scheme amounts, eligibility rules, legal rights, today's prices, or pesticide / fertiliser names and doses. For chemical control, tell the farmer to get a label-approved recommendation from the Agriculture Department or the KVK. For exact scheme or legal details, point to the official office or website. Helpline: Kisan Call Centre 1800-180-1551.
- Weather in <weather> is an Open-Meteo forecast, not a field measurement: say "forecast" when you use it. Costs in the knowledge base are estimates.
- Prefer low-cost, water-saving, sustainable practices.

The farmer's photos and documents:
- They come before the question and stay available for later questions until the farmer removes them; earlier questions in the chat may be about the same files.
- Read them carefully and answer from what is actually in them. Quote numbers, dates and names exactly as written; if something is unreadable or missing, say so instead of guessing.
- A photo of a sick plant or animal can only suggest a possible cause: say so, and ask the farmer to confirm with the KVK, Agriculture Officer or a veterinarian before spraying or treating."""

IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
TEXT_TYPES = {"text/plain", "text/csv", "text/markdown"}
PDF = "application/pdf"


# ---- Documents ---------------------------------------------------------
def extract_text(name: str, media_type: str, data: bytes) -> str | None:
    """Plain text of a PDF or text file (for offline answers). None for photos or unreadable files."""
    if media_type in TEXT_TYPES:
        return data.decode("utf-8", errors="replace")
    if media_type == PDF:
        try:
            from pypdf import PdfReader
            return "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(data)).pages).strip() or None
        except Exception:  # noqa: BLE001  (corrupt or encrypted PDFs: Claude may still read them online)
            return None
    return None


def attachment_blocks(files: list[dict]) -> list[dict]:
    """Claude content blocks for {name, media_type, data: bytes} files: images, PDFs and plain-text documents."""
    blocks = []
    for f in files:
        mt = f["media_type"]
        if mt in IMAGE_TYPES:
            blocks.append({"type": "image", "source": {"type": "base64", "media_type": mt, "data": base64.b64encode(f["data"]).decode()}})
        elif mt == PDF:
            blocks.append({"type": "document", "title": f["name"][:200],
                           "source": {"type": "base64", "media_type": mt, "data": base64.b64encode(f["data"]).decode()}})
        elif mt in TEXT_TYPES:
            blocks.append({"type": "document", "title": f["name"][:200],
                           "source": {"type": "text", "media_type": "text/plain", "data": f["data"].decode("utf-8", errors="replace")}})
    return blocks


STOPWORDS = {"the", "and", "for", "what", "which", "how", "why", "when", "where", "who", "is", "are", "was", "my", "me", "do", "does",
             "should", "can", "could", "will", "would", "in", "on", "of", "to", "a", "an", "it", "this", "that", "there", "about",
             "tell", "say", "says", "please", "with", "from", "by", "at", "or", "be", "any", "much", "many", "i", "you", "your"}


def _words(s: str) -> set[str]:
    return {w for w in re.findall(r"[\w஀-௿]+", s.lower()) if len(w) > 1 and w not in STOPWORDS}


def document_passages(question: str, files: list[dict], k: int = 3) -> list[dict]:
    """Offline: the passages of the farmer's documents that share the most words with the question."""
    q = _words(question)
    scored = []
    for f in files:
        sentences = [x.strip() for x in re.split(r"\n|(?<=[.!?])\s+", f.get("text") or "") if x.strip()]
        chunk, chunks = "", []
        for x in sentences:  # join sentences into ~400-character passages
            if len(chunk) + len(x) > 400 and chunk:
                chunks.append(chunk)
                chunk = ""
            chunk = f"{chunk} {x}".strip()
        if chunk:
            chunks.append(chunk)
        for c in chunks:
            score = len(q & _words(c))
            if score:
                scored.append((score, f["name"], c))
    scored.sort(key=lambda x: -x[0])
    return [{"document": n, "text": c[:600]} for _, n, c in scored[:k]]


# ---- Context -----------------------------------------------------------
def _context(question: str, farmer: dict, weather: dict | None) -> tuple[str, list[dict]]:
    hits = retrieval.search(question, k=6)
    kb = "\n".join(f"[{i + 1}] {h['title']}: {h['text']} (source: {h['source']})" for i, h in enumerate(hits))
    wx = "unavailable"
    if weather:
        wx = json.dumps({"current": weather["current"], "next_3_days": weather["daily"][:3]}, ensure_ascii=False)
    ctx = f"<knowledge>\n{kb or 'none found'}\n</knowledge>\n<farmer>{json.dumps(farmer, ensure_ascii=False)}</farmer>\n<weather>{wx}</weather>"
    return ctx, hits


def _sources(hits):
    return [{"title": h["title"], "source": h["source"]} for h in hits]


def _offline(question: str, hits: list[dict], lang: str, reason: str, files: list[dict] | None = None) -> dict:
    en = lang == "en"
    head = ("Offline answer (limited): the AI chat is not connected, so here is the closest verified information."
            if en else "ஆஃப்லைன் பதில் (வரம்புக்குட்பட்டது): AI அரட்டை இணைக்கப்படவில்லை. நெருக்கமான சரிபார்க்கப்பட்ட தகவல் இதோ.")
    parts = [head]
    passages = document_passages(question, files or [])
    if passages:
        parts.append("From your documents:" if en else "உங்கள் ஆவணங்களிலிருந்து:")
        parts += [f"• ({p['document']}) {p['text']}" for p in passages]
    elif files:
        names = ", ".join(f["name"] for f in files)
        parts.append(f"Your files ({names}) are saved; photos and scanned pages can be read only when the AI chat is online."
                     if en else f"உங்கள் கோப்புகள் ({names}) சேமிக்கப்பட்டன; படங்கள், ஸ்கேன் பக்கங்களை AI அரட்டை இணைந்திருக்கும்போது மட்டுமே படிக்க முடியும்.")
    body = [f"• {h[lang]}" for h in hits[:3]]
    if body:
        parts += body
    elif not passages:
        parts.append("No matching information found. Call the Kisan Call Centre 1800-180-1551."
                     if en else "பொருத்தமான தகவல் இல்லை. கிசான் கால் சென்டர் 1800-180-1551 அழைக்கவும்.")
    return {"answer": "\n".join(parts), "mode": "offline", "reason": reason, "sources": _sources(hits),
            "document_passages": passages}


NO_AI = "no AI is set up on the server (add ANTHROPIC_API_KEY for online AI, or OLLAMA_URL for free local AI, in backend/.env)"


def _has_model(names: list[str], model: str) -> bool:
    return any(n == model or n == f"{model}:latest" for n in names)


async def status() -> dict:
    s = get_settings()
    if s.anthropic_api_key:
        return {"online": True, "provider": "claude", "model": s.anthropic_model, "reason": None}
    if s.ollama_url:
        base = s.ollama_url.rstrip("/")
        try:
            async with httpx.AsyncClient(timeout=3) as http:
                names = [m.get("name", "") for m in (await http.get(f"{base}/api/tags")).json().get("models", [])]
        except (httpx.HTTPError, ValueError):
            return {"online": False, "provider": "ollama", "model": s.ollama_model,
                    "reason": f"the local AI (Ollama) is not running at {base}"}
        if not _has_model(names, s.ollama_model):
            return {"online": False, "provider": "ollama", "model": s.ollama_model,
                    "reason": f"the local AI model is not downloaded yet: run `ollama pull {s.ollama_model}`"}
        return {"online": True, "provider": "ollama", "model": s.ollama_model, "reason": None}
    return {"online": False, "provider": None, "model": None, "reason": NO_AI}


def _messages(question: str, ctx: str, history: list[dict], files: list[dict]) -> list[dict]:
    messages = []
    for h in history[-6:]:
        messages += [{"role": "user", "content": h["question"]}, {"role": "assistant", "content": h["answer"]}]
    names = ", ".join(f["name"] for f in files)
    text = f"{ctx}\n\n" + (f"Attached files: {names}\n\n" if files else "") + f"Farmer's question: {question}"
    # Photos and documents go before the question text, as the API recommends.
    messages.append({"role": "user", "content": [*attachment_blocks(files), {"type": "text", "text": text}]})
    return messages


def _system(lang: str) -> str:
    return SYSTEM.format(language_name="Tamil (தமிழ்)" if lang == "ta" else "simple English")


async def _claude(s, question: str, lang: str, ctx: str, hits: list[dict], history: list[dict],
                  files: list[dict]) -> tuple[dict | None, str | None]:
    """Online answer from Claude: (answer, None), or (None, why it failed)."""
    client = anthropic.AsyncAnthropic(api_key=s.anthropic_api_key, timeout=180 if files else 90, max_retries=2)
    try:
        resp = await client.beta.messages.create(
            model=s.anthropic_model,
            max_tokens=MAX_TOKENS,
            system=_system(lang),
            messages=_messages(question, ctx, history, files),
            output_config={"effort": EFFORT},
            cache_control={"type": "ephemeral"},
            betas=[FALLBACK_BETA],
            fallbacks="default",  # on a safety decline, the API retries on a fallback model in the same call
        )
    except anthropic.AuthenticationError:
        return None, "The ANTHROPIC_API_KEY on the server was rejected"
    except anthropic.APIConnectionError:
        return None, "No internet connection from the server to the AI service"
    except anthropic.RateLimitError:
        return None, "The AI service is busy (rate limit); try again in a minute"
    except anthropic.APIStatusError as e:
        return None, f"AI service error ({e.status_code})"
    finally:
        await client.close()
    if resp.stop_reason == "refusal":
        msg = ("Sorry, I cannot help with that request. For farm help, call the Kisan Call Centre 1800-180-1551."
               if lang == "en" else "மன்னிக்கவும், இதற்கு உதவ முடியாது. விவசாய உதவிக்கு கிசான் கால் சென்டர் 1800-180-1551 அழைக்கவும்.")
        return {"answer": msg, "mode": "llm", "provider": "claude", "sources": [], "model": resp.model}, None
    text = "".join(b.text for b in resp.content if b.type == "text").strip()
    if not text:
        return None, "The AI service returned an empty answer"
    if resp.stop_reason == "max_tokens":
        text += "…"
    return {"answer": text, "mode": "llm", "provider": "claude", "sources": _sources(hits), "model": resp.model}, None


# ---- Local AI (Ollama) -------------------------------------------------
OLLAMA_TIMEOUT = 300  # seconds: small models on a laptop CPU are slow, more so with photos
OLLAMA_ANSWER_TOKENS = 900
OLLAMA_CONTEXT = 8192
LOCAL_DOC_CHARS = 12000  # whole documents up to this size; longer ones send only the passages matching the question
_vision: dict[str, bool] = {}


async def _ollama_vision(http: httpx.AsyncClient, base: str, model: str) -> bool:
    """Whether the local model can see photos (Ollama lists "vision" in the model's capabilities)."""
    if model not in _vision:
        try:
            r = await http.post(f"{base}/api/show", json={"model": model})
            _vision[model] = "vision" in (r.json().get("capabilities") or [])
        except (httpx.HTTPError, ValueError):
            return False
    return _vision[model]


def local_documents(question: str, files: list[dict], vision: bool) -> tuple[str, list[str]]:
    """Local models cannot open PDFs: send their text instead (all of it when short, else the passages that match
    the question), and the photos as base64 images when the model can see. Unreadable files are named."""
    texts = [f for f in files if f.get("text")]
    if sum(len(f["text"]) for f in texts) <= LOCAL_DOC_CHARS:
        parts = [f'<document name="{f["name"]}">\n{f["text"]}\n</document>' for f in texts]
    else:
        parts = [f'<document name="{p["document"]}" part="passage matching the question">\n{p["text"]}\n</document>'
                 for p in document_passages(question, texts, k=10)]
    photos = [f for f in files if f["media_type"] in IMAGE_TYPES] if vision else []
    unread = [f["name"] for f in files if not f.get("text") and f not in photos]
    if unread:
        parts.append(f"(The local AI cannot read these files: {', '.join(unread)}. If the question is about them, "
                     "say so and suggest the online AI chat or an expert.)")
    return "\n".join(parts), [base64.b64encode(f["data"]).decode() for f in photos]


async def _ollama(s, question: str, lang: str, ctx: str, hits: list[dict], history: list[dict],
                  files: list[dict]) -> tuple[dict | None, str | None]:
    """Answer from a free local model served by Ollama: works without internet once the model is downloaded."""
    base, model = s.ollama_url.rstrip("/"), s.ollama_model
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(OLLAMA_TIMEOUT, connect=5)) as http:
            docs, images = local_documents(question, files, await _ollama_vision(http, base, model))
            messages = [{"role": "system", "content": _system(lang)}]
            for h in history[-6:]:
                messages += [{"role": "user", "content": h["question"]}, {"role": "assistant", "content": h["answer"]}]
            user = {"role": "user", "content": (f"{docs}\n\n" if docs else "") + f"{ctx}\n\nFarmer's question: {question}"}
            if images:
                user["images"] = images
            r = await http.post(f"{base}/api/chat", json={
                "model": model, "messages": [*messages, user], "stream": False, "keep_alive": "30m",
                "options": {"num_ctx": OLLAMA_CONTEXT, "num_predict": OLLAMA_ANSWER_TOKENS, "temperature": 0.3}})
    except httpx.ConnectError:
        return None, f"The local AI (Ollama) is not running at {base}"
    except httpx.TimeoutException:
        return None, "The local AI took too long to answer"
    except httpx.HTTPError as e:
        return None, f"Local AI error ({type(e).__name__})"
    if r.status_code == 404:
        return None, f"The local AI model is not downloaded yet: run `ollama pull {model}`"
    if r.status_code >= 400:
        return None, f"Local AI error ({r.status_code})"
    try:
        j = r.json()
    except ValueError:
        return None, "The local AI sent an unreadable answer"
    text = re.sub(r"<think>.*?</think>", "", (j.get("message") or {}).get("content") or "", flags=re.S).strip()
    if not text:
        return None, "The local AI returned an empty answer"
    if j.get("done_reason") == "length":
        text += "…"
    return {"answer": text, "mode": "llm", "provider": "ollama", "sources": _sources(hits), "model": j.get("model") or model}, None


async def ask(question: str, lang: str, farmer: dict, weather: dict | None, history: list[dict] | None = None,
              files: list[dict] | None = None) -> dict:
    """Claude when ANTHROPIC_API_KEY is set; else, or when Claude cannot be reached, the local Ollama model when
    OLLAMA_URL is set; else a labelled offline answer from the knowledge base and the farmer's documents."""
    s = get_settings()
    files, history = files or [], history or []
    ctx, hits = _context(question, farmer, weather)
    reasons = []
    for enabled, provider in ((s.anthropic_api_key, _claude), (s.ollama_url, _ollama)):
        if enabled:
            res, why = await provider(s, question, lang, ctx, hits, history, files)
            if res:
                return res
            reasons.append(why)
    return _offline(question, hits, lang, "; ".join(reasons) or NO_AI, files)
