"""TF-IDF retrieval over the shipped knowledge base, with Tamil / Tanglish keyword expansion."""
import re
from functools import lru_cache

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

from app.services import knowledge

# Tamil script and romanised Tamil words farmers commonly use -> English retrieval terms.
SYNONYMS = {
    "nel": "paddy rice", "நெல்": "paddy rice", "arisi": "rice", "அரிசி": "rice",
    "thanni": "water irrigation", "thanneer": "water irrigation", "தண்ணீர்": "water irrigation", "தண்ணி": "water irrigation",
    "neer": "water irrigation", "நீர்": "water irrigation", "pasanam": "irrigation", "பாசனம்": "irrigation",
    "payir": "crop", "payiru": "crop", "பயிர்": "crop", "nilam": "land soil", "நிலம்": "land soil", "nilathukku": "land soil",
    "mann": "soil", "மண்": "soil", "mazhai": "rain", "மழை": "rain", "vithai": "seed", "விதை": "seed",
    "uram": "fertiliser manure", "உரம்": "fertiliser manure", "poochi": "pest insect", "பூச்சி": "pest insect",
    "noi": "disease", "நோய்": "disease", "subsidy": "subsidy scheme", "maaniyam": "subsidy scheme", "மானியம்": "subsidy scheme",
    "thittam": "scheme", "திட்டம்": "scheme", "kadan": "loan credit", "கடன்": "loan credit", "kaapeedu": "insurance",
    "காப்பீடு": "insurance", "semippu": "storage", "சேமிப்பு": "storage", "kidangu": "warehouse storage", "கிடங்கு": "warehouse storage",
    "thaniyam": "grain", "தானியம்": "grain", "lorry": "truck transport", "vandi": "vehicle transport", "வண்டி": "vehicle transport",
    "santhai": "market", "சந்தை": "market", "maadu": "cattle cow", "மாடு": "cattle cow", "vazhai": "banana", "வாழை": "banana",
    "paruthi": "cotton", "பருத்தி": "cotton", "ulundhu": "black gram", "உளுந்து": "black gram", "kadalai": "groundnut",
    "kalai": "weed weeding", "களை": "weed weeding", "inniku": "today", "இன்று": "today", "velai": "work task", "வேலை": "work task",
    "drip": "drip irrigation", "sottu": "drip irrigation", "சொட்டு": "drip irrigation", "vembu": "neem", "வேம்பு": "neem",
}


def expand(query: str) -> str:
    words = re.findall(r"[\w஀-௿]+", query.lower())
    extra = [SYNONYMS[w] for w in words if w in SYNONYMS]
    extra += [v for k, v in SYNONYMS.items() if len(k) > 3 and k in query.lower() and v not in extra]
    return query + " " + " ".join(extra)


@lru_cache
def _index():
    docs = []
    for key, c in knowledge.crops().items():
        docs.append({"id": f"crop:{key}", "title": c["name_en"],
                     "text": f"{c['name_en']} {c['name_ta']} crop season {c['seasons_en']}. {c['note_en']} Soils: {', '.join(c['soils'])}. "
                             f"Duration {c['duration_days'][0]}-{c['duration_days'][1]} days. Water need {c['water_mm']} mm. Risks: {'; '.join(c['risks_en'])}.",
                     "source": "AgriMate crop knowledge base (FAO water needs, FAO-56 Kc, TN seasons)",
                     "en": f"{c['note_en']} Seasons: {c['seasons_en']}. Risks: {'; '.join(c['risks_en'])}.",
                     "ta": f"{c['note_ta']} பருவம்: {c['seasons_ta']}. ஆபத்துகள்: {'; '.join(c['risks_ta'])}."})
    for s in knowledge.load("schemes")["schemes"]:
        docs.append({"id": f"scheme:{s['key']}", "title": s["name_en"],
                     "text": f"{s['name_en']} {s['name_ta']} {s['category']} scheme subsidy. {s['objective_en']} Eligibility: {s['eligibility_en']} "
                             f"Benefits: {s['benefits_en']} How to apply: {s['apply_en']}",
                     "source": s["official_source"], "en": f"{s['objective_en']} {s['benefits_en']} {s['apply_en']}",
                     "ta": f"{s['objective_ta']} {s['benefits_ta']} {s['apply_ta']}"})
    st = knowledge.load("storage")
    for g, v in st["grains"].items():
        docs.append({"id": f"storage:{g}", "title": f"Safe storage moisture: {v['name_en']}",
                     "text": f"{v['name_en']} grain storage safe moisture {v['safe_moisture_pct']}% long term {v['long_term_moisture_pct']}%. Protect harvested grain from rain humidity.",
                     "source": st["_meta"]["safe_moisture_source"],
                     "en": f"Dry {v['name_en']} to {v['safe_moisture_pct']}% moisture or below before storing ({v['long_term_moisture_pct']}% for long storage).",
                     "ta": f"சேமிக்கும் முன் {v['name_ta']} ஈரப்பதத்தை {v['safe_moisture_pct']}% அல்லது குறைவாக உலர்த்தவும் (நீண்ட சேமிப்புக்கு {v['long_term_moisture_pct']}%)."})
    for m in st["methods"]:
        docs.append({"id": f"storage_method:{m['key']}", "title": m["name_en"],
                     "text": f"{m['name_en']} grain storage rain humidity protection. {m['why_en']}", "source": "AgriMate storage knowledge base", "en": m["why_en"], "ta": m["why_ta"]})
    docs.append({"id": "storage:checklist", "title": "Grain protection checklist", "text": "storage rain protect grain " + " ".join(st["checklist_en"]), "source": "AgriMate storage knowledge base",
                 "en": "; ".join(st["checklist_en"]), "ta": "; ".join(st["checklist_ta"])})
    tr = knowledge.load("transport")
    docs.append({"id": "transport:handling", "title": "Transport and handling",
                 "text": "transport harvest market lower cost shared transport vehicle truck tractor. " + " ".join(tr["handling_en"]) + " " + tr["vehicles"][-1]["note_en"],
                 "source": "AgriMate transport knowledge base (estimates)", "en": "; ".join(tr["handling_en"]), "ta": "; ".join(tr["handling_ta"])})
    for p in knowledge.load("sustainable")["practices"]:
        docs.append({"id": f"practice:{p['key']}", "title": p["title_en"], "text": f"{p['title_en']} {p['body_en']} Caution: {p['caution_en']}",
                     "source": knowledge.load("sustainable")["_meta"]["source"],
                     "en": f"{p['body_en']} Caution: {p['caution_en']}", "ta": f"{p['body_ta']} கவனம்: {p['caution_ta']}"})
    for t in knowledge.load("schedule_template")["tasks"]:
        docs.append({"id": f"task:{t['stage']}:{t['title_en'][:20]}", "title": t["title_en"],
                     "text": f"today work task {t['stage']} {t['title_en']} {t['detail_en']}", "source": "AgriMate generic schedule template",
                     "en": f"{t['title_en']}. {t['detail_en']}", "ta": f"{t['title_ta']}. {t['detail_ta']}"})
    vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)
    matrix = vec.fit_transform([d["text"] for d in docs])
    return docs, vec, matrix


def search(query: str, k: int = 5) -> list[dict]:
    docs, vec, matrix = _index()
    scores = linear_kernel(vec.transform([expand(query)]), matrix)[0]
    order = scores.argsort()[::-1][:k]
    return [{**docs[i], "score": round(float(scores[i]), 3)} for i in order if scores[i] > 0.03]
