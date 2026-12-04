"""Loads the verified knowledge JSON files shipped in app/knowledge."""
import json
from functools import lru_cache
from pathlib import Path

KNOWLEDGE_DIR = Path(__file__).resolve().parents[1] / "knowledge"


@lru_cache
def load(name: str) -> dict:
    return json.loads((KNOWLEDGE_DIR / f"{name}.json").read_text(encoding="utf-8"))


def crops() -> dict:
    return load("crops_tn")["crops"]


def crop(key: str) -> dict | None:
    return crops().get(key)


def pick(d: dict, field: str, lang: str):
    """Return d[field_ta] for Tamil when present, else d[field_en]."""
    return d.get(f"{field}_{lang}") or d.get(f"{field}_en")
